---
name: share
description: Upload a visual-explainer HTML file to a LAN docs server under the target repo directory and return a shareable URL.
---

# Share Visual Explainer

Upload a generated HTML file to a LAN docs server, organized by repository.

## Usage

```text
/visual-explainer:share <file-path>
/visual-explainer:share                        # most recent file, auto-detect repo
/visual-explainer:share --repo <repo-name>     # explicit repo
```

## Flags

- `--repo <name>`: Target repo directory on the docs server. If omitted, detect from `$PWD`.
- `--name <custom-name>`: Override the filename on the server (default: use the source filename).

## Behavior

1. **Locate the file.** If the user gives no path, find the most recently modified `.html` file in `/tmp/visual-explainer/`.

2. **Determine the repo.** Use this priority order:
   - Use the `--repo` flag if the user provides it.
   - Detect from `$PWD`. If the current directory sits under your workspace root (for example `~/work/<RepoName>`), use that repo name.
   - Ask the user which repo owns the file if neither check matches.

3. **Upload via SCP.** Transfer the file to the per-repo directory:
   ```bash
   scp <file> <server-user>@<lan-host>:~/<docs-dir>/ve-uploads/<repo>/<filename>
   ```

4. **Return the URL.** Print the shareable LAN URL:
   ```text
   http://<lan-host>:8081/<repo>/<filename>
   ```

5. **Confirm accessibility.** Verify HTTP 200:
   ```bash
   curl -s -o /dev/null -w '%{http_code}' http://<lan-host>:8081/<repo>/<filename>
   ```

## Directory Structure

```text
/                                   <- browsable index linking all repos
  index.html
  <repo-a>/
    versioning.html
    ...
  <repo-b>/
    docs/visual-explainer/diagrams/   <- nested structure preserved from branch
    versioning.html
    ...
```

The root `index.html` dynamically reads each repo directory listing and presents a browsable card layout.

## Server Details

- **Host**: `<lan-host>` (LAN docs host)
- **Port**: `8081`
- **Upload base**: `~/<docs-dir>/ve-uploads/<repo>/`
- **Serve base**: `http://<lan-host>:8081/<repo>/`
- **Auth**: `<server-user>` (SSH key or configured auth)
- **Index**: `http://<lan-host>:8081/`: root index with all repos

## Example Repo Mapping

| Repo | Directory |
|------|-----------|
| `<repo-a>` | `ve-uploads/<repo-a>/` |
| `<repo-b>` | `ve-uploads/<repo-b>/` |

## Example

```text
> cd ~/work/<RepoName>
> /visual-explainer:generate-web-diagram "gRPC migration phases"
# ... generates /tmp/visual-explainer/grpc-migration.html

> /visual-explainer:share
Detected repo: <repo>
Uploaded: <repo>/grpc-migration.html
URL: http://<lan-host>:8081/<repo>/grpc-migration.html
```
