# Language choice for MyXiaomiRouter

**Keep Python for the shared Windows and LAN/Pi application. Keep native Java on Android.** This recommendation weighs maintenance, offline operation and existing tests. It does not establish a performance winner.

## Evidence from this repository

- `web_screens.BrowserScreens` inherits the Windows screen callbacks from `app.App`. The Pi service imports `lan`. One change to the shared router workflows can reach three deployments, including validation and read-back checks.
- Most operations wait for router or network responses. `dns_benchmark.py` and `speed_test.py` already use thread pools. A language change cannot resolve a slow router response or missing firmware data.
- The current design also has a cost. The headless Docker image installs Tk libraries, and browser code depends on desktop screen methods. Extract device and band information into plain data structures that each interface can render independently.
- Android connects directly to the router. Keeping Java preserves the existing APK build, Android lifecycle and certificate handling. Share sanitized sample router responses and expected results across languages to check parity.

## Where to invest

For the network diagram, calculate device identities, observed bands and links once per refresh. Draw the result locally with Tk Canvas on Windows, inline SVG in the browser and native views on Android. Keep zoom, selection and panning local. A diagram should label unknown connections honestly and distinguish a suggested Wi-Fi network from an observed connection.

Consider C# if a dedicated Windows interface becomes a priority and maintaining a separate client is affordable. Consider Go or Rust for a specific measured bottleneck such as sustained throughput sampling. First compare CPU usage, peak memory, startup time and interaction delays on an actual Pi and Windows PC using identical 20, 100 and 300-device fixtures. Separate router response time from rendering time.

## Validation

The following Windows test selection passed 58 tests during review. It covers shared screens, device events, parity checks, DNS, speed testing and Pi controls. These tests do not measure real Pi performance or Android rendering.

```powershell
.venv\Scripts\python -m unittest test_connections test_web_screens test_parity test_dns_benchmark test_speed_test test_pi_controls
```
