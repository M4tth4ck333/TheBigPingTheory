// Datei: app.js
(() => {
    const runButton = document.getElementById("run-button");
    const codeEditor = document.getElementById("code-editor");
    const outputConsole = document.getElementById("output-console");

    if (!runButton || !codeEditor || !outputConsole) {
        return;
    }

    function builtinRead(filename) {
        if (
            typeof Sk === "undefined" ||
            !Sk.builtinFiles ||
            !Sk.builtinFiles.files ||
            Object.prototype.hasOwnProperty.call(Sk.builtinFiles.files, filename) === false
        ) {
            throw new Error(`File not found: '${filename}'`);
        }
        return Sk.builtinFiles.files[filename];
    }

    runButton.addEventListener("click", async () => {
        if (typeof Sk === "undefined") {
            outputConsole.innerText = "[ERROR] Skulpt (Sk) is not loaded on this page.";
            return;
        }

        const code = codeEditor.value ?? "";
        let output = "";
        runButton.disabled = true;
        outputConsole.innerText = "[INFO] Executing Python via Skulpt...";

        Sk.configure({
            output: (text) => {
                output += text;
            },
            read: builtinRead,
        });

        try {
            await Sk.misceval.asyncToPromise(() =>
                Sk.importMainWithBody("<stdin>", false, code, true)
            );
            outputConsole.innerText = output.length > 0 ? output : "[OK] Execution finished (no stdout).";
        } catch (err) {
            const errorText = err && typeof err.toString === "function" ? err.toString() : String(err);
            outputConsole.innerText = output ? `${output}\n[ERROR] ${errorText}` : `[ERROR] ${errorText}`;
        } finally {
            runButton.disabled = false;
        }
    });
})();
