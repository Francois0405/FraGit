# FraGit

**FraGit** is a lightweight reimplementation of Git written in Python.

The project is based on the concepts and repository structure of Git and aims to provide a practical understanding of how Git works internally by implementing its core mechanisms from scratch.

Rather than treating Git as a black box, FraGit works directly with Git's underlying concepts: objects, SHA-1 hashes, trees, commits, references, the index, and the `.git` directory.

## Features

FraGit currently implements a wide range of Git functionality:

* Repository initialization
* Git object storage and retrieval
* SHA-1 object hashing
* Blobs
* Trees
* Commits
* Annotated and lightweight tags
* Branch and reference resolution
* `HEAD` handling
* Git index / staging area
* File addition and removal
* Working tree status
* File differences
* Checkout
* `.gitignore` parsing
* Short and full object hash resolution
* Commit history/log display
* Tree inspection
* Reference inspection

The currently available commands include:

```text
wyag init
wyag add
wyag rm
wyag commit
wyag status
wyag diff
wyag log
wyag checkout
wyag hash-object
wyag cat-file
wyag ls-tree
wyag ls-files
wyag rev-parse
wyag show-ref
wyag tag
wyag check-ignore
```

These commands are registered through the project's command-line interface using Python's `argparse`.

## Project Structure

```text
FraGit/
├── libwyag.py      # Main Git implementation
├── wyag            # Command-line entry point
├── info            # Study notes: excerpts from the wyag guide
├── LICENSE         # GNU GPL v3
├── README.md
└── .gitignore
```

The `.git` directory is intentionally **not** part of the source structure shown above. It is the Git repository database generated when working with the project.

## How It Works

FraGit models a Git repository using a `GitRepository` class, which keeps track of both the working tree and the `.git` directory. It also reads the repository configuration from `.git/config`.

Git objects are stored using Git's traditional content-addressed model.

For an object, FraGit:

1. Serializes the object.
2. Creates the Git object header.
3. Calculates its SHA-1 hash.
4. Compresses the resulting data with zlib.
5. Stores it under `.git/objects/`.

The object path follows Git's familiar two-character directory prefix:

```text
.git/objects/<first 2 SHA-1 characters>/<remaining 38 characters>
```

This behavior is implemented in the object reading and writing code.

### Git Objects

FraGit currently handles the main Git object types:

```text
blob
tree
commit
tag
```

These are represented through a common `GitObject` base class and specialized implementations such as `GitBlob`, `GitTree`, `GitCommit`, and `GitTag`.

### Commits

Commit objects use Git's key-value-list-message structure (KVLM).

FraGit parses commit metadata such as:

```text
tree
parent
author
```

and separates it from the commit message. Multiple values, such as multiple parents for merge commits, are supported by the parser.

### Trees

Tree objects represent directory structures.

Each tree entry contains information such as:

```text
mode
path
SHA-1
```

FraGit also handles Git's binary 20-byte representation of SHA-1 hashes inside tree objects and reproduces Git's tree sorting rules.

### References

Branches and tags are represented through Git references.

FraGit can resolve:

* `HEAD`
* branches
* tags
* remote branches
* full SHA-1 hashes
* abbreviated SHA-1 hashes

Reference resolution can also follow annotated tags and resolve commits to their corresponding trees when required.

### Index / Staging Area

FraGit includes an implementation of Git's index (staging area).

The index parser reads Git index version 2 and extracts information including:

* File timestamps
* Device and inode information
* File permissions
* UID/GID
* File size
* SHA-1
* Staging information
* File paths

This information is then used by commands such as `add`, `status`, and `ls-files`.

## Installation

FraGit requires Python 3.

Clone the repository:

```bash
git clone https://github.com/Francois0405/FraGit.git
cd FraGit
```

No external Python packages are required for the core implementation.

## Usage

The command-line program can be executed through the `wyag` entry point.

For example, initialize a repository:

```bash
./wyag init
```

Add a file:

```bash
./wyag add file.txt
```

Check the repository status:

```bash
./wyag status
```

Create a commit:

```bash
./wyag commit -m "Initial commit"
```

Inspect the commit history:

```bash
./wyag log
```

Inspect a tree:

```bash
./wyag ls-tree HEAD
```

Inspect tracked files:

```bash
./wyag ls-files
```

## Learning Goals

This project is primarily an educational implementation.

The goal is to understand what happens underneath familiar Git commands and concepts, including:

* How Git stores files
* How content-addressable storage works
* How SHA-1 identifies Git objects
* How commits reference trees and parents
* How trees represent directories
* How branches and tags are implemented
* How `HEAD` is resolved
* How the staging area works
* How Git determines whether files have changed
* How `.gitignore` rules are processed

The implementation therefore favors readability and understanding of Git's internals over feature completeness or production-level compatibility.

## Platform and tested status

The code contains handling for Unix-specific modules such as `pwd` and `grp`, while also providing a fallback for platforms where those modules are unavailable.

The core flow was checked by hand on Windows 11 with Python 3.12, in a fresh directory:
`init` → `add` → `status` → `commit` → `status` → `log`, `ls-files`, `ls-tree HEAD`, `cat-file commit HEAD`, `diff <path>`, `tag`,
`show-ref`, `rev-parse HEAD` and `check-ignore` all finish without errors. `diff` requires a path argument (`wyag diff <path>`).

Three bugs found by that run were fixed in `libwyag.py`:

- `index_write` crashed on Windows (`OverflowError`) because the index stores device, inode, uid, gid and size in 4 bytes and
  Windows `os.stat` returns larger values. They are now truncated to 32 bits, as Git does.
- `commit` on a detached HEAD wrote an empty line to `HEAD` instead of the new commit hash.
- `status` crashed before the first commit because `HEAD` does not resolve yet; it now treats `HEAD` as an empty tree.

Linux and macOS were not run here. The commands not listed above (`rm`, `checkout`, `hash-object`) and the packed-ref, merge and
symbolic-link cases were not exercised. There are no automated tests in the repository.

## Limitations

FraGit is **not intended to be a drop-in replacement for Git**.

Some Git features are not implemented or are simplified. For example, checkout currently expects an empty destination directory, and symbolic-link handling is explicitly marked as a future task.

The implementation should therefore be considered an educational project and an exploration of Git's internal architecture.

## Credits & Acknowledgements

This project was developed with the help of **[Write yourself a Git!](https://wyag.thb.lt/)** by **Thibault Polge**.

The guide provides a detailed, educational walkthrough of Git's internals and the implementation of a simplified Git client called `wyag`. It was used as the primary learning resource and reference for understanding Git's repository structure, object model, index, references, commits, trees, and core commands.

FraGit builds upon those concepts while extending and modifying the implementation as part of my own exploration of Git internals.

**Original guide:**
https://wyag.thb.lt/

**Author:** Thibault Polge

The original `wyag` project and guide are distributed under their respective licenses. See the original project for details.

## License

GNU General Public License v3.0; see [`LICENSE`](LICENSE).

## Repository notes

`__pycache__/libwyag.cpython-312.pyc` is tracked by Git even though `.gitignore` lists `__pycache__/`; `git rm --cached __pycache__/libwyag.cpython-312.pyc` would untrack it.

## Author

**Francois**

Built as an exploration of Git internals and as an implementation exercise in Python.