# Updating Clip Studio Kit Hub

1. Start from the latest `main` and create a branch, such as `codex/update-caption-export`.
2. Put skills and agent prompts in the relevant folder under `plugins/`. Put shared tool instructions and upstream provenance in `tools/`. Update the README, API reference, and plugin metadata when the change affects setup, usage, or packaging.
3. Run `.\.venv\Scripts\python.exe -m unittest -v test_studio` for server, media, or API changes. Run `git diff --check` and verify changed commands, paths, and manifests before committing.
4. Stage the intended paths, review `git diff --cached`, and commit with a message that names the change.
5. Push with `git push -u origin HEAD`, then open a pull request into `main`. Include a short summary and test results. Wait for the Windows smoke tests before merging.

Update [the upstream catalog](tools/README.md) and `toolkit-repos.txt` together when adding or removing a project. When updating an upstream checkout, record its verified URL and commit in `tools/upstream-revisions.txt`. Keep upstream licenses with any third-party source you have permission to redistribute.
