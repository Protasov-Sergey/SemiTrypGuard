SemiTrypGuard Studio v1.0.0
Linux x86_64

INSTALLATION

1. Extract the distribution archive into a user-owned directory.
2. Open a terminal in the extracted SemiTrypGuard directory.
3. Run ./Prepare.sh once.
4. Run ./Start.sh.

Open the local URL displayed by the launcher in your browser.

For automatic browser opening:
    ./Start.sh --open-browser

For a different port:
    ./Start.sh --port 8502

For a different study workspace:
    ./Start.sh --workspace "/absolute/path/to/workspace"

USER DATA

The default workspace is ~/SemiTrypGuard_workspace.
Studies, analysis results, settings and launch logs are stored there.
Use absolute paths when selecting local research files.

Stop Studio with Ctrl+C in its launcher terminal.
Do not stop the application during an active import or computation.

To relocate the installation, extract the original distribution archive
into the new directory and run Prepare.sh again.
Do not move an already prepared Python runtime.

Keep your workspace when replacing or removing the application.

SYSTEM REQUIREMENTS

Linux x86_64 with a compatible glibc-based environment and a web browser.
Python is included. No separate Python or Conda installation is required.
No internet connection is required to prepare or start the application.

Acceptance environment: Arch Linux x86_64, glibc 2.44.
Other Linux distributions require additional compatibility validation.

Demo research data and the biological benchmark are not included.
A synthetic tutorial can be generated within the application.

INTERNAL RELEASE CANDIDATE
Public distribution authorization is pending.
