# HyperFlow for VS Code

This extension opens the original HyperFlow app from this repository's `main` line in a VS Code editor tab. It starts the same local backend and React app used by `scripts/run-lan-demo.sh`, so the app's existing editor, AI assistant, tuning, testing, collaborative debugging, and performance pages stay connected to their original APIs.

## Requirements

- macOS and VS Code 1.85 or newer
- Open the original HyperFlow repository folder in VS Code
- Python dependencies installed in `backend/.venv` from `backend/requirements.txt`
- Frontend dependencies installed with `npm --prefix frontend ci`
- For live OpenAI features, configure `backend/.env` with `AI_MODE=live` and a valid provider key. `AI_MODE=mock` uses mock responses.
- Optional ML packages and local model execution require the dependencies listed in `backend/requirements-ml-extras.txt` and the project's local trusted execution configuration.

The current launcher is macOS-only because it uses the repository's LAN demo script. The script binds the frontend to the local Wi-Fi interface so teammates on the same network can join shared rooms. It does not publish HyperFlow to the public internet. Keep the project and scripts trusted before starting it.

## Run from VS Code

1. Open the HyperFlow repository root as your VS Code workspace.
2. Open the Command Palette and run **HyperFlow: Open Workspace**.
3. The extension starts the backend and frontend. The first launch can take up to 90 seconds.
4. Run **HyperFlow: Stop Local Workspace** to stop both services. Closing the HyperFlow editor tab or VS Code also stops them.
5. The **HyperFlow** output channel contains startup logs and the LAN URL. Share that URL only with teammates on your trusted Wi-Fi network.

If startup fails, open **View → Output → HyperFlow**. Missing virtual environment or frontend packages are the most common setup issues.

## Build a VSIX

From the repository root:

```sh
npm --prefix frontend ci
cd vscode-extension
npx @vscode/vsce package
```

Install the resulting `hyperflow-vscode-0.1.1.vsix` with **Extensions: Install from VSIX...** in VS Code. The VSIX can be installed locally; publishing to the Visual Studio Marketplace is a separate step.
