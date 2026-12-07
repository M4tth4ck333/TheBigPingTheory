from __future__ import annotations

import datetime
import os
import pathlib
import threading
from typing import Any

from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    create_engine,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import (
    declarative_base,
    relationship,
    scoped_session,
    sessionmaker,
)

BASE_DIR = pathlib.Path(__file__).resolve().parent
DB_PATH = os.getenv("TEAS_DB_PATH", str(BASE_DIR / "teasesraect.db"))

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)
SessionLocal = scoped_session(
    sessionmaker(bind=engine, expire_on_commit=False)
)
Base = declarative_base()


def get_session():
  """Gibt eine thread-lokale SQLAlchemy-Session zurück."""
  return SessionLocal()


class FileModel(Base):
  __tablename__ = "files"

  id = Column(Integer, primary_key=True)
  filename = Column(String, nullable=False)
  filetype = Column(String, nullable=True)
  data = Column(LargeBinary, nullable=True)
  timestamp = Column(String, default=lambda: datetime.datetime.now().isoformat())


class ScanModel(Base):
  __tablename__ = "scans"

  id = Column(Integer, primary_key=True)
  scan_type = Column(String, nullable=False)
  result_id = Column(Integer, ForeignKey("files.id"), nullable=True)
  heuristik = Column(String, nullable=True)
  timestamp = Column(String, default=lambda: datetime.datetime.now().isoformat())
  file = relationship("FileModel")


class QemuVMModel(Base):
  __tablename__ = "qemu_vms"

  id = Column(Integer, primary_key=True)
  name = Column(String, nullable=False)
  image_path = Column(String, nullable=False)
  memory = Column(Integer, default=512)
  cpus = Column(Integer, default=1)
  net_mode = Column(String, default="user")
  extra_args = Column(String, nullable=True)
  status = Column(String, default="gestoppt")
  timestamp = Column(String, default=lambda: datetime.datetime.now().isoformat())


Base.metadata.create_all(engine)


class DBManager:
  def add_file(
      self,
      filename: str,
      data: bytes | bytearray | memoryview,
      filetype: str | None = None,
  ) -> int:
    session = get_session()
    try:
      file_entry = FileModel(
          filename=filename, data=bytes(data), filetype=filetype
      )
      session.add(file_entry)
      session.commit()
      return int(file_entry.id)
    except Exception:
      session.rollback()
      raise
    finally:
      session.close()

  def add_scan(
      self,
      scan_type: str,
      file_id: int | None,
      heuristik: str | None = None,
  ) -> int:
    session = get_session()
    try:
      scan_entry = ScanModel(
          scan_type=scan_type, result_id=file_id, heuristik=heuristik
      )
      session.add(scan_entry)
      session.commit()
      return int(scan_entry.id)
    except Exception:
      session.rollback()
      raise
    finally:
      session.close()

  def get_latest_scans(self, limit: int = 10) -> list[dict[str, Any]]:
    session = get_session()
    try:
      scans = (
          session.query(ScanModel)
          .order_by(ScanModel.id.desc())
          .limit(limit)
          .all()
      )
      return [
          {
              "id": s.id,
              "scan_type": s.scan_type,
              "result_id": s.result_id,
              "filename": s.file.filename if s.file else None,
              "heuristik": s.heuristik,
              "timestamp": s.timestamp,
          }
          for s in scans
      ]
    finally:
      session.close()

  def add_qemu_vm(
      self,
      name: str,
      image_path: str,
      memory: int = 512,
      cpus: int = 1,
      net_mode: str = "user",
      extra_args: str | None = "",
      status: str = "gestoppt",
  ) -> int:
    session = get_session()
    try:
      vm_entry = QemuVMModel(
          name=name,
          image_path=image_path,
          memory=memory,
          cpus=cpus,
          net_mode=net_mode,
          extra_args=extra_args,
          status=status,
      )
      session.add(vm_entry)
      session.commit()
      return int(vm_entry.id)
    except Exception:
      session.rollback()
      raise
    finally:
      session.close()

  def update_qemu_vm_status(self, vm_id: int, status: str) -> bool:
    session = get_session()
    try:
      vm = session.query(QemuVMModel).filter_by(id=vm_id).first()
      if not vm:
        return False
      vm.status = status
      session.commit()
      return True
    except Exception:
      session.rollback()
      raise
    finally:
      session.close()

  def get_all_qemu_vms(self) -> list[dict[str, Any]]:
    session = get_session()
    try:
      vms = session.query(QemuVMModel).order_by(QemuVMModel.id.asc()).all()
      return [
          {
              "id": v.id,
              "name": v.name,
              "image_path": v.image_path,
              "memory": v.memory,
              "cpus": v.cpus,
              "net_mode": v.net_mode,
              "extra_args": v.extra_args,
              "status": v.status,
              "timestamp": v.timestamp,
          }
          for v in vms
      ]
    finally:
      session.close()

  def threaded_file_upload(
      self,
      filename: str,
      data: bytes | bytearray | memoryview,
      filetype: str | None = None,
  ) -> threading.Thread:
    def worker() -> None:
      try:
        file_id = self.add_file(filename, data, filetype)
        print(
            f"[Thread-{threading.current_thread().name}] Datei {filename}"
            f" gespeichert (ID: {file_id})"
        )
      except SQLAlchemyError as exc:
        print(
            f"[Thread-{threading.current_thread().name}] DB-Fehler bei"
            f" {filename}: {exc}"
        )

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
  dbm = DBManager()
  threads = []
  for i in range(3):
    fname = f"testfile_{i}.txt"
    payload = f"Testinhalt {i}".encode()
    threads.append(dbm.threaded_file_upload(fname, payload, filetype="text/plain"))
  for t in threads:
    t.join()

  vm_id = dbm.add_qemu_vm(
      name="testbot",
      image_path="/pfad/zu/image.qcow2",
      memory=256,
      cpus=1,
      net_mode="user",
      extra_args="",
      status="gestoppt",
  )
  print("Neue VM-ID:", vm_id)
  print("Alle VMs:", dbm.get_all_qemu_vms())
  print("Letzte Scans:", dbm.get_latest_scans())
