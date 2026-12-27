# User guide

## Windows

Extract the entire Windows ZIP, keeping app and runtime beside the EXE.
Choose a writable location. Double-click SemiTrypGuard Studio.exe, wait for
the browser, and keep the launcher open. Use Stop and exit when finished.
Studies are saved in the studies folder beside the EXE. Back up this folder
before moving, updating or replacing the installation.

## Linux

Extract the TAR.GZ in a user-owned directory. From its SemiTrypGuard folder:

    ./Prepare.sh
    ./Start.sh

The default workspace is ~/SemiTrypGuard_workspace. Use --workspace with a
separate absolute folder if desired. Open the printed loopback address in a
browser. On a remote host use an SSH tunnel, not public server exposure.
Ctrl+C stops the launcher. For relocation, extract the original archive
again and prepare the runtime at its new location; preserve the workspace.

## Biological example

Close Studio. Extract the separate PXD049007 ZIP to a temporary directory.
It contains studies/study_pxd049007_demo and accompanying documentation.
Copy the entire study directory without changing any files or names:

- Windows: into studies beside SemiTrypGuard Studio.exe.
- Linux: into ~/SemiTrypGuard_workspace (or the explicit --workspace folder).

Do not overwrite a study of the same name; retain a backup and inspect the
existing copy instead. Restart Studio. Select My studies / My research,
choose the PXD049007 study and open the analytical Studio. This is a
precomputed study, not its raw mass spectrometry acquisition archive.

Use Coverage, Matrix, Network and Site explorer to examine MEROPS-linked
evidence. Select organism and evidence level before exporting results.
Use Methods for definitions; the evidence associations do not establish
enzymatic causality. Export results with their provenance and back up studies.
