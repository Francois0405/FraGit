# FraGit

FraGit is an educational implementation of Git's core repository mechanisms in Python. It exposes how content-addressed objects, references and the staging index fit together behind familiar version-control commands. It is designed for learning and experimentation, not as a full Git replacement.

## What it implements

- Git-style object storage using zlib and SHA-1 object identifiers.
- Blob, tree, commit and tag objects.
- Branches, tags, symbolic and detached `HEAD` handling.
- Index parsing and writing, including 32-bit filesystem metadata fields.
- Staging, working-tree status, diffs, checkout and object inspection.
- A command-line interface built with Python's standard library.

The implementation supports Git index version 2 and a focused set of common repository operations. It does not aim for full Git compatibility or every index, merge, submodule and platform edge case.

## Quick start

Requires Python 3; no third-party packages are needed for the core commands.

```bash
git clone https://github.com/Francois0405/FraGit.git
cd FraGit
```

Initialize and use FraGit in a new directory:

```bash
mkdir /tmp/fagit-demo
cd /tmp/fagit-demo
python /path/to/FraGit/wyag init .
printf 'Hello from FraGit\n' > hello.txt
python /path/to/FraGit/wyag add hello.txt
python /path/to/FraGit/wyag status
python /path/to/FraGit/wyag commit -m "Add greeting"
python /path/to/FraGit/wyag log
```

The commit command reads the user's standard Git configuration (`user.name` and `user.email`). Alternatively, run `./wyag` from this repository when operating inside a FraGit-managed working tree.

Available commands include `init`, `add`, `rm`, `commit`, `status`, `diff`, `log`, `checkout`, `hash-object`, `cat-file`, `ls-tree`, `ls-files`, `rev-parse`, `show-ref`, `tag` and `check-ignore`.

## Implementation notes

Each object is serialized with its Git object header, hashed with SHA-1 and stored compressed under `.git/objects/<first-two-hex>/<remaining-hex>`. Trees refer to blobs and subtrees by object ID; commits refer to a tree and optional parent commits. Branch names and `HEAD` are stored as references. The version-2 index records staged file metadata and blob IDs; fields that Git stores in 32 bits are truncated to their on-disk width to accommodate larger filesystem values.

## Tests

Run the standard-library regression suite with:

```bash
python -m unittest discover -s tests -v
```

It covers index writing with large filesystem metadata, detached-HEAD commits, status before the first commit and the init/add/commit/status flow. The tests were run on Linux; the tests use temporary directories and are written without platform-specific path assumptions, but Windows has not been tested in this workspace.

## Attribution

FraGit follows the concepts and educational structure of Thibault Polge's [*Write yourself a Git!*](https://wyag.thb.lt/). The guide is an excellent explanation of Git's object model and repository layout. FraGit is a learning project and is not affiliated with or endorsed by Git.

## License

Licensed under the GNU GPL v3; see [LICENSE](LICENSE).
