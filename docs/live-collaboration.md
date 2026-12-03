# Live collaboration for teammates

HyperFlow synchronizes code and participant presence through a backend WebSocket room. Every collaborator must open the same reachable frontend URL and room invite. A link containing `localhost` or `127.0.0.1` reaches only the computer that opened it.

## Same Wi-Fi demo

On the Mac hosting the demo, run:

```bash
cd /Users/kaydub/hyperflow
bash scripts/run-lan-demo.sh
```

The launcher picks free backend and frontend ports if the usual ones are busy, so your existing local app can stay running. Open the printed LAN URL on the host Mac. Create a room there and share its invite link. Teammates must be on the same trusted Wi-Fi/LAN. Keep the terminal open while collaborating; press Ctrl+C to stop both LAN demo servers. This launcher binds the Vite development server to the local network and keeps the API behind the Vite proxy. It does not provide internet hosting or user authentication.

## Connection behavior

The workspace shows a connected state and online participant count after the WebSocket room handshake. If connection fails, the page displays a reason and retries. For teammates outside the same network, use a properly hosted deployment with authentication and a backend origin allowlist; a localhost invite cannot reach another computer.
