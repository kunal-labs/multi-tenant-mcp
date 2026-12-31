# Layer 3: Isolated Workspaces

At 9:00 on Monday, Alice asks Ryde's in-app assistant to email her December receipts. The report engine builds a PDF showing her Visa •••• 4242 and her home pickup at 42 Maple St. At 9:01, Northwind's travel assistant asks for the December team travel report, and the same report process picks it up.

## Run it

```bash
make build
python3 experiments/03_isolated_workspaces/run.py           # naive and fixed
python3 experiments/03_isolated_workspaces/run.py --naive
python3 experiments/03_isolated_workspaces/run.py --fixed
```

## What you'll see

**Naive: one long-lived report process.** Three things survive from Alice's request to Northwind's:
- pages the PDF library kept in memory
- a file it left in a shared temp folder
- a payments key the process inherited from the host

Northwind's report goes out with Alice's personal receipt attached, and the report code can read Ryde's payments key.

**Fixed: a fresh worker for every report.**
1. Each report starts a new worker process from a clean template.
2. The worker gets only the rows for this report. It inherits no passwords, keys or settings from the host.
3. It gets its own temp folder, which is deleted when it exits.
4. It runs with a memory limit.
5. When the report is done, the worker is thrown away.

Northwind's report contains only Northwind's trips, the payments key isn't visible, and the temp folder is gone.

**Why it's built this way.** You can't audit every library you depend on, and leftovers usually come from code you didn't write. Making the worker the boundary means anything that goes wrong inside it disappears with it. A separate process, not a separate thread, because threads in one process share memory.

**The cost.** About 50 ms per report, almost all of it process start-up. Reusing a warm worker within the same profile and session would cut that without mixing customers.

## Things to try

- In `WORKER`, change `Path(workdir, "pages.txt")` to `Path(tempfile.gettempdir(), "ryde_report_engine_pages.txt")` and rerun with `--fixed` to see Alice's receipt leak again.
- In `fixed_build_report`, remove `env=...` and see the payments key reappear.
- Time the naive and fixed versions with more runs: `run_experiment(fixed_runs=50)`.

## Limits

A separate process isolates memory, files and inherited settings, which is enough for a PDF library. Tools that run scripts written by customers need a stronger sandbox, such as gVisor, a microVM or Wasm. The memory limit uses POSIX process limits, so this runs on Linux and macOS.
