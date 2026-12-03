const vscode = require("vscode");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");

let demoProcess;
let panel;
let output;
let stopRequested = false;

function writeOutput(message) {
  output ??= vscode.window.createOutputChannel("HyperFlow");
  output.appendLine(message);
}

function workspaceRoot() {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function stopDemo() {
  stopRequested = true;
  if (!demoProcess) {
    vscode.window.showInformationMessage("HyperFlow is already stopped.");
    return;
  }

  const processToStop = demoProcess;
  demoProcess = undefined;
  writeOutput("Stopping the HyperFlow local demo.");
  processToStop.kill("SIGINT");
  setTimeout(() => {
    if (processToStop.exitCode === null && processToStop.signalCode === null) {
      processToStop.kill("SIGTERM");
    }
  }, 5000).unref();

  if (panel) {
    const panelToClose = panel;
    panel = undefined;
    panelToClose.dispose();
  }
  vscode.window.showInformationMessage("HyperFlow local demo stopped.");
}

function getHttpStatus(url) {
  return new Promise((resolve, reject) => {
    const request = http.get(url, (response) => {
      response.resume();
      resolve(response.statusCode ?? 500);
    });
    request.setTimeout(1500, () => request.destroy(new Error("request timed out")));
    request.on("error", reject);
  });
}

async function waitForFrontend(url, child, timeoutMs = 90000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (stopRequested) throw new Error("HyperFlow startup was stopped.");
    if (child.exitCode !== null || child.signalCode !== null) {
      throw new Error("The HyperFlow demo process exited before the web app was ready. See the HyperFlow output channel.");
    }
    try {
      const status = await getHttpStatus(url);
      if (status >= 200 && status < 400) return;
    } catch {
      // The frontend can take a few seconds to start after the backend.
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("HyperFlow did not become ready within 90 seconds. See the HyperFlow output channel.");
}

function webviewHtml(webview, frontendUrl) {
  const nonce = [...Array(24)].map(() => Math.random().toString(36)[2]).join("");
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}'; frame-src http://127.0.0.1:* http://localhost:*;">
  <style nonce="${nonce}">
    html, body { height: 100%; margin: 0; overflow: hidden; background: #111318; }
    iframe { display: block; width: 100%; height: 100%; border: 0; background: #111318; }
  </style>
</head>
<body>
  <iframe title="HyperFlow ML workspace" src="${frontendUrl}" sandbox="allow-scripts allow-same-origin allow-forms allow-downloads allow-popups"></iframe>
</body>
</html>`;
}

async function openHyperFlow() {
  if (process.platform !== "darwin") {
    vscode.window.showErrorMessage("The original HyperFlow LAN demo launcher currently supports macOS only.");
    return;
  }

  const root = workspaceRoot();
  if (!root) {
    vscode.window.showErrorMessage("Open the HyperFlow project folder in VS Code first.");
    return;
  }
  const launcher = path.join(root, "scripts", "run-lan-demo.sh");
  if (!fs.existsSync(launcher)) {
    vscode.window.showErrorMessage("This workspace does not contain scripts/run-lan-demo.sh. Open the original HyperFlow main project folder.");
    return;
  }
  if (demoProcess && demoProcess.exitCode === null && demoProcess.signalCode === null && panel) {
    panel.reveal(vscode.ViewColumn.One);
    return;
  }

  stopRequested = false;
  let capturedOutput = "";
  writeOutput(`Starting original HyperFlow from ${root}`);
  panel?.dispose();
  panel = undefined;

  try {
    const url = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: "Starting HyperFlow", cancellable: false },
      async () => new Promise((resolve, reject) => {
        const child = spawn("bash", [launcher], {
          cwd: root,
          env: { ...process.env, PYTHONUNBUFFERED: "1" },
          stdio: ["ignore", "pipe", "pipe"],
        });
        demoProcess = child;
        let frontendPort;
        const consume = (chunk) => {
          const text = chunk.toString();
          capturedOutput += text;
          for (const line of text.split(/\r?\n/)) if (line) writeOutput(line);
          const match = capturedOutput.match(/frontend port:\s*(\d+)\./);
          if (match) frontendPort = Number(match[1]);
        };
        child.stdout.on("data", consume);
        child.stderr.on("data", consume);
        child.once("error", reject);
        child.once("exit", (code, signal) => {
          if (demoProcess === child) demoProcess = undefined;
          if (code !== 0 && !stopRequested) reject(new Error(`HyperFlow launcher exited (${signal || code}). See the HyperFlow output channel.`));
        });

        const waitForPort = async () => {
          const deadline = Date.now() + 90000;
          while (!frontendPort && Date.now() < deadline && !stopRequested) {
            if (child.exitCode !== null || child.signalCode !== null) {
              throw new Error("HyperFlow launcher stopped before reporting its frontend port. See the HyperFlow output channel.");
            }
            await new Promise((done) => setTimeout(done, 250));
          }
          if (!frontendPort) throw new Error("HyperFlow did not report a frontend port. See the HyperFlow output channel.");
          const frontendUrl = `http://127.0.0.1:${frontendPort}`;
          await waitForFrontend(frontendUrl, child);
          resolve(frontendUrl);
        };
        waitForPort().catch(reject);
      }),
    );

    panel = vscode.window.createWebviewPanel("hyperflow.workspace", "HyperFlow", vscode.ViewColumn.One, {
      enableScripts: true,
      retainContextWhenHidden: true,
      localResourceRoots: [],
    });
    panel.webview.html = webviewHtml(panel.webview, url);
    panel.onDidDispose(() => {
      panel = undefined;
      if (demoProcess && !stopRequested) stopDemo();
    });
    writeOutput(`HyperFlow is ready at ${url}`);
    vscode.window.showInformationMessage("HyperFlow is running in VS Code. The LAN launcher exposes it to devices on your Wi-Fi.");
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    writeOutput(message);
    if (demoProcess) {
      const failedProcess = demoProcess;
      demoProcess = undefined;
      failedProcess.kill("SIGINT");
    }
    vscode.window.showErrorMessage(message);
  }
}

function activate(context) {
  output = vscode.window.createOutputChannel("HyperFlow");
  context.subscriptions.push(output);
  context.subscriptions.push(vscode.commands.registerCommand("hyperflow.open", openHyperFlow));
  context.subscriptions.push(vscode.commands.registerCommand("hyperflow.stop", stopDemo));
}

function deactivate() {
  if (demoProcess) {
    stopRequested = true;
    demoProcess.kill("SIGINT");
  }
}

module.exports = { activate, deactivate };
