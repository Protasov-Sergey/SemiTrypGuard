# User guide

## Windows

1. Download the Windows ZIP from [v1.0.0](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/tag/v1.0.0).
2. Extract the entire archive into a writable folder. Keep the application and runtime beside the EXE.
3. Double-click `SemiTrypGuard Studio.exe` and wait for the browser to open. Keep the launcher open.
4. Use **Stop and exit** when finished.

Studies are stored in the `studies` folder beside the EXE. Back up this folder before moving or replacing the installation.

## Linux

1. Download the Linux archive from [v1.0.0](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/tag/v1.0.0) and extract it into a user-owned directory.
2. Open a terminal in the extracted SemiTrypGuard directory and run:

   ```bash
   ./Prepare.sh
   ./Start.sh
   ```

3. Open the displayed local address in a browser. For a remote host, access the local service through an SSH tunnel.
4. Press Ctrl+C in the launcher terminal to stop Studio.

The default workspace is `~/SemiTrypGuard_workspace`. To select another workspace, use:

```bash
./Start.sh --workspace "/absolute/path/to/workspace"
```

To relocate the application, extract the original archive again, run `./Prepare.sh` at the new location and preserve the workspace.

## Open the biological demonstration

1. Download the [PXD049007 study](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/download/v1.0.0/SemiTrypGuard_PXD049007_Biological_Demo_v1.0.0.zip).
2. Close Studio and extract the ZIP to a temporary directory.
3. Copy the complete `studies/study_pxd049007_demo` folder into your study workspace:
   - Windows: `studies` beside `SemiTrypGuard Studio.exe`.
   - Linux: `~/SemiTrypGuard_workspace` or the workspace selected with `--workspace`.
4. Preserve the folder name and contents. If it already exists, back up and inspect the existing study instead of overwriting it.
5. Restart Studio. Open **My studies / My research**, select the PXD049007 study and open the analytical Studio.

## Work with studies

1. Open **New study** to import your identification files, FASTA and search information, or **Demonstration** to create the built-in synthetic tutorial.
2. Select an existing study in **My studies / My research** to return to its results.
3. Explore sequence context and motifs. Open **Biological evidence** to use Coverage, Matrix, Network and Site explorer.
4. Select the organism, evidence level and, where applicable, the protease of interest.
5. Use the export controls to save results and their provenance. Back up your study workspace.

See [Scientific methods](SCIENTIFIC_METHODS.md) for analytical definitions.
