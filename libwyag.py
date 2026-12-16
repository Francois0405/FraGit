import argparse      # Used to build the Command Line Interface (CLI)
import configparser  # Used to read and write the .git/config INI files
from datetime import datetime
try:
    import grp, pwd  # Used for Unix file permissions (ignored on Windows)
except ModuleNotFoundError:
    pass 
from fnmatch import fnmatch
import hashlib       # Used for SHA-1 hashing of Git objects
from math import ceil
import os            # Used for file system operations (creating folders, reading paths)
import re            # Regular expressions
import sys           # Used to read the raw command-line arguments passed by the user
import zlib          # Used to compress and decompress Git objects
import difflib   # Used to calculate the shortest path of edits between two files

# ==============================================================================
# CLI SETUP: ARGPARSE
# ==============================================================================
# This creates the main parser for our program (e.g., when you type "python main.py")
argparser = argparse.ArgumentParser(description="The stupidest content tracker")

# This creates a subparser to handle specific Git commands (like "init", "commit", "add")
argsubparsers = argparser.add_subparsers(title="Commands", dest="command")
argsubparsers.required = True # Forces the user to provide a command. "python main.py" alone will fail.

def main(argv=sys.argv[1:]):
    """
    The main entry point of the program. It parses the command line arguments
    and routes the user to the correct function using a match/case statement.
    """
    args = argparser.parse_args(argv)
    match args.command:
        case "add"          : cmd_add(args)
        case "cat-file"     : cmd_cat_file(args)
        case "check-ignore" : cmd_check_ignore(args)
        case "checkout"     : cmd_checkout(args)
        case "commit"       : cmd_commit(args)
        case "diff"         : cmd_diff(args)
        case "hash-object"  : cmd_hash_object(args)
        case "init"         : cmd_init(args)
        case "log"          : cmd_log(args)
        case "ls-files"     : cmd_ls_files(args)
        case "ls-tree"      : cmd_ls_tree(args)
        case "rev-parse"    : cmd_rev_parse(args)
        case "rm"           : cmd_rm(args)
        case "show-ref"     : cmd_show_ref(args)
        case "status"       : cmd_status(args)
        case "tag"          : cmd_tag(args)
        case _              : print("Bad command.")

# ==============================================================================
# CORE CLASSES
# ==============================================================================
class GitRepository (object):
    """
    Represents a Git repository. It holds the paths to the working tree 
    (your project files) and the git directory (the .git folder).
    """

    worktree = None # Where the actual project files live
    gitdir = None   # Where Git stores its internal database (.git)
    conf = None     # Holds the parsed configuration from .git/config

    def __init__(self, path, force=False):
        self.worktree = path
        self.gitdir = os.path.join(path, ".git")

        # Unless 'force' is True, we verify that this is actually a valid Git repo
        # by checking if the .git folder exists.
        if not (force or os.path.isdir(self.gitdir)):
            raise Exception(f"Not a Git repository {path}")

        # Read the configuration file located at .git/config
        self.conf = configparser.ConfigParser()
        cf = repo_file(self, "config")

        if cf and os.path.exists(cf):
            self.conf.read([cf])
        elif not force:
            raise Exception("Configuration file missing")

        # Verify the repository format version. Git dictates this must be 0 for standard repos.
        if not force:
            vers = int(self.conf.get("core", "repositoryformatversion"))
            if vers != 0:
                raise Exception(f"Unsupported repositoryformatversion: {vers}")

# ==============================================================================
# HELPER FUNCTIONS (Path calculations & File system operations)
# ==============================================================================

def repo_path(repo, *path):
    """
    Computes a path inside the repo's .git directory.
    The *path makes the function variadic. It takes multiple string arguments and joins them.
    Example: repo_path(repo, "refs", "heads", "main") -> "/path/to/.git/refs/heads/main"
    """
    return os.path.join(repo.gitdir, *path)

def repo_dir(repo, *path, mkdir=False):
    """
    Same as repo_path, but it verifies if the resulting path is an actual directory.
    If mkdir=True, it will physically create the directory on the hard drive if it's missing.
    """
    path = repo_path(repo, *path)

    if os.path.exists(path):
        if (os.path.isdir(path)):
            return path
        else:
            raise Exception(f"Not a directory {path}")

    if mkdir:
        os.makedirs(path)
        return path
    else:
        return None

def repo_file(repo, *path, mkdir=False):
    """
    Gets the path for a specific file inside the .git directory.
    If mkdir=True, it isolates the directory portion of the path and creates those folders 
    so the file can be safely written later.
    Example: repo_file(repo, "refs", "tags", "v1.0", mkdir=True) creates the "refs/tags" folders.
    """
    # *path[:-1] gets everything except the last element (the filename itself)
    # This creates the parent directories if they don't exist.
    if repo_dir(repo, *path[:-1], mkdir=mkdir):
        return repo_path(repo, *path)

def repo_default_config():
    """
    Creates and returns a default Git configuration parser object.
    These are the standard default settings every new Git repository requires.
    """
    ret = configparser.ConfigParser()

    ret.add_section("core")
    # 0 is the standard format. 1 means extensions are used. >1 means unsupported.
    ret.set("core", "repositoryformatversion", "0")
    # Disables tracking of Unix file permissions (chmod) changes.
    ret.set("core", "filemode", "false")
    # False means this repository has a worktree (it's not a server-side "bare" repo).
    ret.set("core", "bare", "false")

    return ret

def repo_create(path):
    """
    The engine behind 'git init'. It creates a brand new repository at the given path,
    building the necessary .git folder and all its required sub-folders and files.
    """
    # Instantiate the repository. force=True overrides the check requiring an existing .git folder.
    repo = GitRepository(path, True)

    # Make sure the worktree either doesn't exist yet, or is a completely empty directory.
    if os.path.exists(repo.worktree):
        if not os.path.isdir(repo.worktree):
            raise Exception(f"{path} is not a directory!")
        if os.path.exists(repo.gitdir) and os.listdir(repo.gitdir):
            raise Exception(f"{path} is not empty!")
    else:
        os.makedirs(repo.worktree)

    # Build the required internal folder structure of Git using assert to verify they were created.
    assert repo_dir(repo, "branches", mkdir=True)
    assert repo_dir(repo, "objects", mkdir=True)
    assert repo_dir(repo, "refs", "tags", mkdir=True)
    assert repo_dir(repo, "refs", "heads", mkdir=True)

    # Create .git/description (Used by older gitweb servers, mostly a legacy file)
    with open(repo_file(repo, "description"), "w") as f:
        f.write("Unnamed repository; edit this file 'description' to name the repository.\n")

    # Create .git/HEAD (This file tracks which branch you are currently on)
    with open(repo_file(repo, "HEAD"), "w") as f:
        f.write("ref: refs/heads/master\n")

    # Create .git/config (Writes the default config settings generated earlier)
    with open(repo_file(repo, "config"), "w") as f:
        config = repo_default_config()
        config.write(f)

    return repo

# ==============================================================================
# COMMAND IMPLEMENTATIONS
# ==============================================================================

# This links the "init" command to the CLI parser.
# When a user types "wyag init <path>", this configuration handles it.
argsp = argsubparsers.add_parser("init", help="Initialize a new, empty repository.")
argsp.add_argument("path",
                   metavar="directory",
                   nargs="?",
                   default=".",
                   help="Where to create the repository.")

argsp = argsubparsers.add_parser("cat-file",
                                 help="Provide content of repository objects")

argsp.add_argument("type",
                   metavar="type",
                   choices=["blob", "commit", "tag", "tree"],
                   help="Specify the type")

argsp.add_argument("object",
                   metavar="object",
                   help="The object to display")

argsp = argsubparsers.add_parser(
    "hash-object",
    help="Compute object ID and optionally creates a blob from a file")

argsp.add_argument("-t",
                   metavar="type",
                   dest="type",
                   choices=["blob", "commit", "tag", "tree"],
                   default="blob",
                   help="Specify the type")

argsp.add_argument("-w",
                   dest="write",
                   action="store_true",
                   help="Actually write the object into the database")

argsp.add_argument("path",
                   help="Read object from <file>")

argsp = argsubparsers.add_parser("log", help="Display history of a given commit.")

argsp.add_argument("commit",
                   default="HEAD",
                   nargs="?",
                   help="Commit to start at.")

argsp = argsubparsers.add_parser("ls-tree", help="Pretty-print a tree object.")
argsp.add_argument("-r",
                   dest="recursive",
                   action="store_true",
                   help="Recurse into sub-trees")

argsp.add_argument("tree",
                   help="A tree-ish object.")

argsp = argsubparsers.add_parser("checkout", help="Checkout a commit inside of a directory.")

argsp.add_argument("commit",
                   help="The commit or tree to checkout.")

argsp.add_argument("path",
                   help="The EMPTY directory to checkout on.")

argsp = argsubparsers.add_parser("show-ref", help="List references.")

argsp = argsubparsers.add_parser(
    "tag",
    help="List and create tags")

argsp.add_argument("-a",
                   action="store_true",
                   dest="create_tag_object",
                   help="Whether to create a tag object")

argsp.add_argument("name",
                   nargs="?",
                   help="The new tag's name")

argsp.add_argument("object",
                   default="HEAD",
                   nargs="?",
                   help="The object the new tag will point to")

argsp = argsubparsers.add_parser(
    "rev-parse",
    help="Parse revision (or other objects) identifiers")

argsp.add_argument("--wyag-type",
                   metavar="type",
                   dest="type",
                   choices=["blob", "commit", "tag", "tree"],
                   default=None,
                   help="Specify the expected type")

argsp.add_argument("name",
                   help="The name to parse")

argsp = argsubparsers.add_parser("ls-files", help = "List all the stage files")
argsp.add_argument("--verbose", action="store_true", help="Show everything.")

argsp = argsubparsers.add_parser("check-ignore", help = "Check path(s) against ignore rules.")
argsp.add_argument("path", nargs="+", help="Paths to check")

argsp = argsubparsers.add_parser("status", help = "Show the working tree status.")

argsp = argsubparsers.add_parser("rm", help="Remove files from the working tree and the index.")
argsp.add_argument("path", nargs="+", help="Files to remove")

def cmd_rm(args):
    repo = repo_find()
    rm(repo, args.path)

argsp = argsubparsers.add_parser("add", help = "Add files contents to the index.")
argsp.add_argument("path", nargs="+", help="Files to add")

def cmd_add(args):
    repo = repo_find()
    expanded_paths = []
    
    # We need the ignore rules so `add .` doesn't track junk files
    rules = gitignore_read(repo) 
    gitdir_prefix = repo.gitdir + os.path.sep

    for path in args.path:
        abspath = os.path.abspath(path)
        
        if os.path.isdir(abspath):
            # Crawl the directory
            for root, dirs, files in os.walk(abspath):
                # Never look inside the .git database!
                if root == repo.gitdir or root.startswith(gitdir_prefix):
                    continue
                    
                for f in files:
                    full_path = os.path.join(root, f)
                    rel_path = os.path.relpath(full_path, repo.worktree)
                    
                    # Only add the file if it passes the ignore check
                    if not check_ignore(rules, rel_path):
                        expanded_paths.append(full_path)
        else:
            # It's a single file, just add it directly
            expanded_paths.append(abspath)

    # Pass the fully expanded list to your original add() function
    add(repo, expanded_paths)

argsp = argsubparsers.add_parser("commit", help="Record changes to the repository.")

argsp.add_argument("-m",
                   metavar="message",
                   dest="message",
                   help="Message to associate with this commit.")

argsp = argsubparsers.add_parser("diff", help="Show changes between the working tree and the index.")
argsp.add_argument("path", help="The specific file to compare.")

def cmd_diff(args):
    """
    Compares the current state of a physical file on the hard drive 
    against the cached version sitting in the Git Index.
    """
    repo = repo_find()
    index = index_read(repo)

    # 1. Standardize the file path
    abspath = os.path.abspath(args.path)
    rel_path = os.path.relpath(abspath, repo.worktree)
    
    # 2. Find the file in the staging area (Index)
    index_entry = None
    for e in index.entries:
        if e.name == rel_path:
            index_entry = e
            break
    
    if not index_entry:
        print(f"fatal: '{args.path}' is not tracked in the index.")
        return

    # 3. Pull the ORIGINAL data from the Git database (.git/objects/)
    blob = object_read(repo, index_entry.sha)
    # Split the raw bytes into a list of strings (one per line)
    original_lines = blob.blobdata.decode("utf8").splitlines()

    # 4. Pull the CURRENT data from the physical hard drive
    if not os.path.exists(abspath):
        print(f"fatal: '{args.path}' has been deleted from the hard drive.")
        return
        
    with open(abspath, "r") as f:
        current_lines = f.read().splitlines()

    # 5. Calculate the differences
    # unified_diff calculates the exact insertions and deletions needed to turn A into B.
    diff = difflib.unified_diff(
        original_lines, 
        current_lines, 
        fromfile=f"a/{rel_path}", 
        tofile=f"b/{rel_path}", 
        lineterm=""
    )

    # 6. Print to the terminal with ANSI colors!
    has_diff = False
    for line in diff:
        has_diff = True
        if line.startswith("+") and not line.startswith("+++"):
            # Green for additions
            print(f"\033[32m{line}\033[0m") 
        elif line.startswith("-") and not line.startswith("---"):
            # Red for deletions
            print(f"\033[31m{line}\033[0m") 
        elif line.startswith("@@"):
            # Cyan for line number coordinates
            print(f"\033[36m{line}\033[0m") 
        else:
            # Default white/bold for headers
            print(f"\033[1m{line}\033[0m")
            
    if not has_diff:
        print("No changes.")

def cmd_commit(args):
    repo = repo_find()
    index = index_read(repo)
    # Create trees, grab back SHA for the root tree.
    tree = tree_from_index(repo, index)

    # Create the commit object itself
    commit = commit_create(repo,
                           tree,
                           object_find(repo, "HEAD"),
                           gitconfig_user_get(gitconfig_read()),
                           datetime.now(),
                           args.message)

    # Update HEAD so our commit is now the tip of the active branch.
    active_branch = branch_get_active(repo)
    if active_branch: # If we're on a branch, we update refs/heads/BRANCH
        with open(repo_file(repo, os.path.join("refs/heads", active_branch)), "w") as fd:
            fd.write(commit + "\n")
    else: # Otherwise, we update HEAD itself.
        with open(repo_file(repo, "HEAD"), "w") as fd:
            fd.write(commit + "\n")

def cmd_checkout(args):
    repo = repo_find()

    obj = object_read(repo, object_find(repo, args.commit))

    # If the object is a commit, we grab its tree
    if obj.fmt == b'commit':
        obj = object_read(repo, obj.kvlm[b'tree'].decode("ascii"))

    # Verify that path is an empty directory
    if os.path.exists(args.path):
        if not os.path.isdir(args.path):
            raise Exception(f"Not a directory {args.path}!")
        if os.listdir(args.path):
            raise Exception(f"Not empty {args.path}!")
    else:
        os.makedirs(args.path)

    tree_checkout(repo, obj, os.path.realpath(args.path))

def tree_checkout(repo, tree, path):
    for item in tree.items:
        obj = object_read(repo, item.sha)
        dest = os.path.join(path, item.path)

        if obj.fmt == b'tree':
            os.mkdir(dest)
            tree_checkout(repo, obj, dest)
        elif obj.fmt == b'blob':
            # @TODO Support symlinks (identified by mode 12****)
            with open(dest, 'wb') as f:
                f.write(obj.blobdata)

def cmd_init(args):
    """
    The wrapper function triggered by the CLI. 
    It passes the user-provided path to the actual repo_create logic.
    """
    repo_create(args.path)

def repo_find(path=".", required=True):
    """
    Finds the root of a Git repository by looking for a .git folder.
    If it doesn't find it in the current directory, it climbs up the directory 
    tree (to the parent folder) recursively until it finds one or hits the root of the OS.
    """
    path = os.path.realpath(path) # Get the absolute, resolved path

    # Base case 1: We found a .git directory here! Return the Repo object.
    if os.path.isdir(os.path.join(path, ".git")):
        return GitRepository(path)

    # If we haven't returned, calculate the parent directory path
    parent = os.path.realpath(os.path.join(path, ".."))

    # Base case 2: We hit the root of the filesystem (e.g., "/" on Linux or "C:\" on Windows)
    if parent == path:
        if required:
            raise Exception("No git directory.")
        else:
            return None

    # Recursive step: Call this exact same function again, but looking in the parent folder
    return repo_find(parent, required)

def cmd_cat_file(args):
    repo = repo_find()
    cat_file(repo, args.object, fmt=args.type.encode())

def cat_file(repo, obj, fmt=None):
    obj = object_read(repo, object_find(repo, obj, fmt=fmt))
    sys.stdout.buffer.write(obj.serialize())

def cmd_hash_object(args):
    if args.write:
        repo = repo_find()
    else:
        repo = None

    with open(args.path, "rb") as fd:
        sha = object_hash(fd, args.type.encode(), repo)
        print(sha)

def cmd_log(args):
    """
    The bridge function for 'wyag log'. 
    Finds the starting commit and hands it off to the print engine.
    """
    repo = repo_find()
    # Resolve the starting point (e.g., HEAD, a branch name, or a raw hash)
    start_sha = object_find(repo, args.commit)
    print_log(repo, start_sha)

def print_log(repo, sha, seen=None):
    """
    Recursively crawls the commit history backward, formatting and printing 
    each commit to the terminal with ANSI colors, matching standard Git.
    """
    if seen is None:
        seen = set()

    # Base cases: we reached the end of history, or we already printed this commit
    if not sha or sha in seen:
        return
    seen.add(sha)

    # Read the commit object from the database
    commit = object_read(repo, sha)
    assert commit.fmt == b'commit'

    # Extract the raw message
    message = commit.kvlm[None].decode("utf8").strip()

    # Extract and parse the Author and Date
    # Git stores authors like: "Linus Torvalds <linus@linux.org> 1528498800 +0200"
    author_raw = commit.kvlm.get(b'author')
    if type(author_raw) == list:
        author_raw = author_raw[0]
    author_raw = author_raw.decode("utf8") if author_raw else "Unknown"
    
    # Split the string from the right to separate the name/email from the timestamps
    author_parts = author_raw.rsplit(" ", 2)
    
    if len(author_parts) == 3:
        author_name = author_parts[0]
        try:
            # Convert the raw UNIX timestamp back into a human-readable date
            timestamp = int(author_parts[1])
            tz = author_parts[2]
            dt = datetime.fromtimestamp(timestamp)
            date_str = dt.strftime("%a %b %d %H:%M:%S %Y") + f" {tz}"
        except ValueError:
            date_str = "Unknown Date"
    else:
        author_name = author_raw
        date_str = "Unknown Date"

    # --- PRINT TO TERMINAL ---
    # \033[33m turns the text YELLOW. \033[0m resets it to normal.
    print(f"\033[33mcommit {sha}\033[0m")
    print(f"Author: {author_name}")
    print(f"Date:   {date_str}")
    print()
    
    # Indent the commit message exactly like standard Git does
    for line in message.splitlines():
        print(f"    {line}")
    print()

    # --- RECURSE TO PARENTS ---
    # Find the parent commit(s) and call this function on them
    if b'parent' in commit.kvlm:
        parents = commit.kvlm[b'parent']
        
        # A commit can have multiple parents if it was a merge!
        if type(parents) != list:
            parents = [parents]
        
        for p in parents:
            print_log(repo, p.decode("ascii"), seen)

def cmd_ls_tree(args):
    repo = repo_find()
    ls_tree(repo, args.tree, args.recursive)

def ls_tree(repo, ref, recursive=None, prefix=""):
    sha = object_find(repo, ref, fmt=b"tree")
    obj = object_read(repo, sha)
    for item in obj.items:
        if len(item.mode) == 5:
            type = item.mode[0:1]
        else:
            type = item.mode[0:2]

        match type: # Determine the type.
            case b'04': type = "tree"
            case b'10': type = "blob" # A regular file.
            case b'12': type = "blob" # A symlink. Blob contents is link target.
            case b'16': type = "commit" # A submodule
            case _: raise Exception(f"Weird tree leaf mode {item.mode}")

        if not (recursive and type=='tree'): # This is a leaf
            print(f"{'0' * (6 - len(item.mode)) + item.mode.decode('ascii')} {type} {item.sha}\t{os.path.join(prefix, item.path)}")
        else: # This is a branch, recurse
            ls_tree(repo, item.sha, recursive, os.path.join(prefix, item.path))

def cmd_show_ref(args):
    repo = repo_find()
    refs = ref_list(repo)
    show_ref(repo, refs, prefix="refs")

def show_ref(repo, refs, with_hash=True, prefix=""):
    if prefix:
        prefix = prefix + '/'
    for k, v in refs.items():
        if type(v) == str and with_hash:
            print (f"{v} {prefix}{k}")
        elif type(v) == str:
            print (f"{prefix}{k}")
        else:
            show_ref(repo, v, with_hash=with_hash, prefix=f"{prefix}{k}")

def cmd_tag(args):
    repo = repo_find()

    if args.name:
        tag_create(repo,
                   args.name,
                   args.object,
                   create_tag_object = args.create_tag_object)
    else:
        refs = ref_list(repo)
        show_ref(repo, refs["tags"], with_hash=False)

def cmd_rev_parse(args):
    if args.type:
        fmt = args.type.encode()
    else:
        fmt = None

    repo = repo_find()

    print (object_find(repo, args.name, fmt, follow=True))

def cmd_ls_files(args):
    repo = repo_find()
    index = index_read(repo)
    if args.verbose:
        print(f"Index file format v{index.version}, containing {len(index.entries)} entries.")

    for e in index.entries:
        print(e.name)
        if args.verbose:
            entry_type = { 0b1000: "regular file",
                           0b1010: "symlink",
                           0b1110: "git link" }[e.mode_type]
            print(f"  {entry_type} with perms: {e.mode_perms:o}")
            print(f"  on blob: {e.sha}")
            print(f"  created: {datetime.fromtimestamp(e.ctime[0])}.{e.ctime[1]}, modified: {datetime.fromtimestamp(e.mtime[0])}.{e.mtime[1]}")
            print(f"  device: {e.dev}, inode: {e.ino}")
            try:
                print(f"  user: {pwd.getpwuid(e.uid).pw_name} ({e.uid})  group: {grp.getgrgid(e.gid).gr_name} ({e.gid})")
            except NameError:
                # These modules are not available on Windows, so just use the less-nice info.
                print(f"  user: {e.uid}  group: {e.gid}")
            print(f"  flags: stage={e.flag_stage} assume_valid={e.flag_assume_valid}")

def cmd_check_ignore(args):
    repo = repo_find()
    rules = gitignore_read(repo)
    for path in args.path:
        if check_ignore(rules, path):
            print(path)

def cmd_status(_):
    repo = repo_find()
    index = index_read(repo)

    cmd_status_branch(repo)
    cmd_status_head_index(repo, index)
    print()
    cmd_status_index_worktree(repo, index)

def cmd_status_branch(repo):
    branch = branch_get_active(repo)
    if branch:
        print(f"On branch {branch}.")
    else:
        print(f"HEAD detached at {object_find(repo, 'HEAD')}")

def cmd_status_head_index(repo, index):
    print("Changes to be committed:")

    # Before the first commit HEAD points to a branch with no commit yet.
    head = tree_to_dict(repo, "HEAD") if object_find(repo, "HEAD") else dict()
    for entry in index.entries:
        if entry.name in head:
            if head[entry.name] != entry.sha:
                print("  modified:", entry.name)
            del head[entry.name] # Delete the key
        else:
            print("  added:   ", entry.name)

    # Keys still in HEAD are files that we haven't met in the index,
    # and thus have been deleted.
    for entry in head.keys():
        print("  deleted: ", entry)

def cmd_status_index_worktree(repo, index):
    print("Changes not staged for commit:")

    ignore = gitignore_read(repo)

    gitdir_prefix = repo.gitdir + os.path.sep

    all_files = list()

    # We begin by walking the filesystem
    for (root, _, files) in os.walk(repo.worktree, True):
        if root==repo.gitdir or root.startswith(gitdir_prefix):
            continue
        for f in files:
            full_path = os.path.join(root, f)
            rel_path = os.path.relpath(full_path, repo.worktree)
            all_files.append(rel_path)

    # We now traverse the index, and compare real files with the cached
    # versions.

    for entry in index.entries:
        full_path = os.path.join(repo.worktree, entry.name)

        # That file *name* is in the index

        if not os.path.exists(full_path):
            print("  deleted: ", entry.name)
        else:
            stat = os.stat(full_path)

            # Compare metadata
            ctime_ns = entry.ctime[0] * 10**9 + entry.ctime[1]
            mtime_ns = entry.mtime[0] * 10**9 + entry.mtime[1]
            if (stat.st_ctime_ns != ctime_ns) or (stat.st_mtime_ns != mtime_ns):
                # If different, deep compare.
                # @FIXME This *will* crash on symlinks to dir.
                with open(full_path, "rb") as fd:
                    new_sha = object_hash(fd, b"blob", None)
                    # If the hashes are the same, the files are actually the same.
                    same = entry.sha == new_sha

                    if not same:
                        print("  modified:", entry.name)

        if entry.name in all_files:
            all_files.remove(entry.name)

    print()
    print("Untracked files:")

    for f in all_files:
        # @TODO If a full directory is untracked, we should display
        # its name without its contents.
        if not check_ignore(ignore, f):
            print(" ", f)

# ==============================================================================
# GIT OBJECT BASE CLASS
# ==============================================================================

class GitObject (object):
    """
    The base class for all Git objects (Blobs, Commits, Trees, Tags).
    It defines the basic structure that all specific object types must follow.
    """

    def __init__(self, data=None):
        if data != None:
            self.deserialize(data) # If we pass existing data, decode it
        else:
            self.init()            # If not, create an empty object

    def serialize(self, repo):
        """
        Converts the logical Python object back into raw bytes ready to be 
        saved to the disk. Every specific GitObject (like GitBlob or GitCommit) 
        MUST write their own version of this function, which is why it raises an error here.
        """
        raise Exception("Unimplemented!")

    def deserialize(self, data):
        """
        Takes raw bytes read from the disk and converts them into logical 
        Python variables. Subclasses must implement this.
        """
        raise Exception("Unimplemented!")

    def init(self):
        pass # Just do nothing. This is a reasonable default!

# ==============================================================================
# READING & WRITING OBJECTS
# ==============================================================================

def object_read(repo, sha):
    """
    Read object 'sha' from the Git repository. 
    It decompresses the file, extracts the header, and returns a GitObject.
    """
    # Git stores objects using the first 2 characters of the hash as a directory, 
    # and the remaining 38 characters as the filename.
    # e.g., Hash 'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391' becomes:
    # .git/objects/e6/9de29bb2d1d6434b8b29ae775ad8c2e48c5391
    path = repo_file(repo, "objects", sha[0:2], sha[2:])

    if not os.path.isfile(path):
        return None

    # Open the file in 'rb' (Read Binary) mode because it is zlib compressed
    with open (path, "rb") as f:
        raw = zlib.decompress(f.read())

        # READ THE HEADER
        # Format: [type] [space] [size] [null_byte] [content]

        # 1. Find the first space character (b' ')
        x = raw.find(b' ')
        # 2. Extract everything before the space. This is the object type (e.g., b'blob')
        fmt = raw[0:x]

        # 3. Find the null byte (b'\x00'), starting the search from where the space was
        y = raw.find(b'\x00', x)
        # 4. Extract the size number between the space and the null byte
        size = int(raw[x:y].decode("ascii"))
        
        # 5. Safety check: Ensure the stated size matches the actual size of the content
        if size != len(raw)-y-1:
            raise Exception(f"Malformed object {sha}: bad length")

        # Pick the correct class constructor based on the 'fmt' we just read
        match fmt:
            case b'commit' : c=GitCommit
            case b'tree'   : c=GitTree
            case b'tag'    : c=GitTag
            case b'blob'   : c=GitBlob
            case _:
                raise Exception(f"Unknown type {fmt.decode('ascii')} for object {sha}")

        # Call the constructor, passing ONLY the content (everything after the null byte)
        return c(raw[y+1:])

def object_write(obj, repo=None):
    """
    Takes a GitObject, builds the Git header, hashes it, compresses it, 
    and saves it to the .git/objects directory.
    """
    # 1. Ask the object to convert its internal data into raw bytes
    data = obj.serialize()
    
    # 2. Construct the standard Git header: [type] [space] [size] [null_byte] [content]
    result = obj.fmt + b' ' + str(len(data)).encode() + b'\x00' + data
    
    # 3. Calculate the SHA-1 hash of the entire string (header + content)
    # .hexdigest() returns the classic 40-character string
    sha = hashlib.sha1(result).hexdigest()

    if repo:
        # Calculate where this file should be saved, creating the 2-character directory if needed
        path=repo_file(repo, "objects", sha[0:2], sha[2:], mkdir=True)

        # Only write the file if it doesn't already exist (Git objects are immutable, so 
        # same hash always means same content)
        if not os.path.exists(path):
            with open(path, 'wb') as f:
                # Compress the raw string using zlib and write it to the disk
                f.write(zlib.compress(result))
                
    # Return the hash so the user (or the calling function) knows the file's "name"
    return sha

class GitBlob(GitObject):
    fmt=b'blob'

    def serialize(self):
        return self.blobdata

    def deserialize(self, data):
        self.blobdata = data

def object_hash(fd, fmt, repo=None):
    """ Hash object, writing it to repo if provided."""
    data = fd.read()

    # Choose constructor according to fmt argument
    match fmt:
        case b'commit' : obj=GitCommit(data)
        case b'tree'   : obj=GitTree(data)
        case b'tag'    : obj=GitTag(data)
        case b'blob'   : obj=GitBlob(data)
        case _: raise Exception(f"Unknown type {fmt}!")

    return object_write(obj, repo)

def kvlm_parse(raw, start=0, dct=None):
    """
    Parses a Git Commit (KVLM) into a Python dictionary.
    This is a recursive function that extracts one Key-Value pair, 
    and then calls itself to extract the next one.
    """
    if not dct:
        dct = dict()
        # WARNING: In Python, you CANNOT declare the argument as dct=dict() in the 
        # function definition. If you do, the dictionary is created once when the program 
        # starts, and ALL calls to this function will share and endlessly grow the SAME dictionary.

    # 1. FIND THE NEXT SPACE AND NEWLINE
    # We search for the first space (separates key and value) 
    # and the first newline (ends the value).
    spc = raw.find(b' ', start)
    nl = raw.find(b'\n', start)

    # ==========================================
    # BASE CASE: We reached the Commit Message
    # ==========================================
    # If there are no more spaces (spc < 0) or the newline comes BEFORE the space (nl < spc),
    # it means we hit a blank line. In Git's KVLM format, a blank line means the headers 
    # are over, and everything remaining in the file is the commit message.
    if (spc < 0) or (nl < spc):
        assert nl == start
        # We store the raw commit message in the dictionary using 'None' as the key.
        dct[None] = raw[start+1:]
        return dct

    # ==========================================
    # RECURSIVE CASE: Parse a Key-Value pair
    # ==========================================
    
    # The key is everything from where we started up to the first space.
    key = raw[start:spc]

    # Find the end of the value. 
    # TRICKY GIT RULE: If a value is really long (like a PGP signature), Git splits it 
    # into multiple lines, but adds a SPACE at the beginning of the continuation lines.
    end = start
    while True:
        end = raw.find(b'\n', end+1)
        # ord(' ') gets the byte value of a space. 
        # If the next character after the newline is NOT a space, the value is complete. break!
        if raw[end+1] != ord(' '): break

    # Grab the value. 
    # We use .replace(b'\n ', b'\n') to remove those extra spaces Git added for multi-line values.
    value = raw[spc+1:end].replace(b'\n ', b'\n')

    # Add it to our dictionary.
    if key in dct:
        # If the key already exists (e.g., a commit can have MULTIPLE 'parent' hashes if it's a merge),
        # we convert the dictionary value into a list to hold all of them.
        if type(dct[key]) == list:
            dct[key].append(value)
        else:
            dct[key] = [ dct[key], value ]
    else:
        dct[key]=value

    # Recurse! Call the function again starting right after the newline we just found.
    return kvlm_parse(raw, start=end+1, dct=dct)

def kvlm_serialize(kvlm):
    """
    Takes a parsed dictionary of a commit and turns it back into the raw bytes
    needed to save it to the disk.
    """
    ret = b''

    # 1. Output the headers (tree, parent, author, etc.)
    for k in kvlm.keys():
        # Skip the commit message for now, it must go at the very end
        if k == None: continue
        val = kvlm[k]
        
        # Normalize everything into a list so we can loop through it 
        # (in case there are multiple 'parent' keys)
        if type(val) != list:
            val = [ val ]

        for v in val:
            # Format: [key] [space] [value] [newline]
            # .replace adds the leading space back to multi-line values to respect Git's format
            ret += k + b' ' + (v.replace(b'\n', b'\n ')) + b'\n'

    # 2. Append the blank line and the commit message
    ret += b'\n' + kvlm[None]

    return ret

class GitCommit(GitObject):
    """
    The specific GitObject subclass for Commits.
    It links our base object system to the KVLM parser we just wrote.
    """
    fmt=b'commit'

    def deserialize(self, data):
        self.kvlm = kvlm_parse(data)

    def serialize(self):
        return kvlm_serialize(self.kvlm)

    def init(self):
        self.kvlm = dict()

# ==============================================================================
# TREES (DIRECTORY STRUCTURES)
# ==============================================================================

class GitTreeLeaf (object):
    """
    Represents a single item (a file or a sub-folder) inside a Git Tree.
    """
    def __init__(self, mode, path, sha):
        self.mode = mode  # The file permissions (e.g., '100644' for a normal file, '040000' for a directory)
        self.path = path  # The name of the file or folder
        self.sha = sha    # The 40-character hex hash of the object this leaf points to

def tree_parse_one(raw, start=0):
    """
    Reads a single GitTreeLeaf from the raw binary data of a Tree object.
    Format: [mode] [space] [path] [null_byte] [20-byte binary SHA-1]
    """
    # 1. Find the space that separates the mode from the path
    x = raw.find(b' ', start)
    assert x-start == 5 or x-start==6

    # Read the mode (file permissions)
    mode = raw[start:x]
    if len(mode) == 5:
        # Normalize to six bytes by padding with a leading zero if necessary
        mode = b"0" + mode

    # 2. Find the null byte that separates the path from the SHA-1 hash
    y = raw.find(b'\x00', x)
    # Read the path (file or folder name)
    path = raw[x+1:y]

    # 3. Read the SHA-1 hash.
    # CRITICAL: Unlike other objects, Git saves the SHA-1 in trees as raw 20-byte binary 
    # to save space, NOT as a 40-character hex string. 
    # We read the 20 bytes (y+1 to y+21) and convert them to a massive integer.
    raw_sha = int.from_bytes(raw[y+1:y+21], "big")
    
    # Convert that massive integer back into a standard 40-character hex string.
    # "040x" means: pad with zeros to 40 characters, format as lowercase hex.
    sha = format(raw_sha, "040x")
    
    # Return the new starting position for the next leaf (y+21), and the leaf object itself.
    return y+21, GitTreeLeaf(mode, path.decode("utf8"), sha)

def tree_parse(raw):
    """
    Loops through the raw data of a Tree object, extracting leaves until it hits the end.
    Returns a list of GitTreeLeaf objects.
    """
    pos = 0
    max = len(raw)
    ret = list()
    while pos < max:
        pos, data = tree_parse_one(raw, pos)
        ret.append(data)

    return ret

def tree_leaf_sort_key(leaf):
    """
    Git requires tree items to be strictly sorted.
    However, directories (modes starting with '4') are sorted as if their 
    names ended with a '/'. This function provides that sorting key.
    """
    if leaf.mode.startswith(b"4"):
        return leaf.path + "/"
    else:
        return leaf.path

def tree_serialize(obj):
    """
    Converts a GitTree object back into raw binary data for saving to the disk.
    """
    # 1. Sort the items exactly how Git expects them
    obj.items.sort(key=tree_leaf_sort_key)
    ret = b''
    
    for i in obj.items:
        # Append mode and space
        ret += i.mode
        ret += b' '
        # Append path and null byte
        ret += i.path.encode("utf8")
        ret += b'\x00'
        
        # Convert the 40-character hex SHA-1 back into a 20-byte raw binary format
        sha = int(i.sha, 16)
        ret += sha.to_bytes(20, byteorder="big")
        
    return ret

class GitTree(GitObject):
    """
    The specific GitObject subclass for Trees (directories).
    """
    fmt=b'tree'

    def deserialize(self, data):
        self.items = tree_parse(data)

    def serialize(self):
        return tree_serialize(self)

    def init(self):
        self.items = list()
# ==============================================================================
# REFERENCES (REFS, BRANCHES, AND HEAD)
# ==============================================================================

def ref_resolve(repo, ref):
    """
    Resolves a reference (like 'HEAD' or 'refs/heads/master') into a 40-char SHA-1 hash.
    Git references can be recursive. For example, HEAD usually contains:
    'ref: refs/heads/master', which in turn contains the actual hash.
    This function recursively follows those breadcrumbs until it hits a raw hash.
    """
    path = repo_file(repo, ref)

    # Base Case 1: The ref file doesn't exist yet (e.g., a brand new repo has 
    # a HEAD pointing to 'master', but 'master' has no commits yet).
    if not os.path.isfile(path):
        return None

    with open(path, 'r') as fp:
        # Read the file and strip the trailing newline character (\n)
        data = fp.read()[:-1]
        
    # Recursive Case: If the file says "ref: [path]", follow that new path!
    if data.startswith("ref: "):
        return ref_resolve(repo, data[5:])
    else:
        # Base Case 2: It's just a standard 40-character hash string.
        return data

def ref_list(repo, path=None):
    """
    Crawls the `.git/refs` directory and returns a dictionary of all tags and branches.
    This is heavily used by the `show-ref` command to list your project's branches.
    """
    if not path:
        path = repo_dir(repo, "refs")
    
    ret = dict()
    
    # Sort the directory list so the output is deterministic and clean
    for f in sorted(os.listdir(path)):
        can = os.path.join(path, f)
        if os.path.isdir(can):
            # If it's a folder (like refs/tags/), recurse into it
            ret[f] = ref_list(repo, can)
        else:
            # If it's a file, resolve it to get the hash
            ret[f] = ref_resolve(repo, can)

    return ret

def ref_create(repo, ref_name, sha):
    """
    Writes a 40-character hash into a text file under `.git/refs/`.
    This is literally all a branch or a lightweight tag is: a text file containing a hash.
    """
    with open(repo_file(repo, "refs/" + ref_name), 'w') as fp:
        fp.write(sha + "\n")

# ==============================================================================
# TAGS
# ==============================================================================

class GitTag(GitCommit):
    """
    A Tag Object. It inherits completely from GitCommit because its internal structure
    is identical (a KVLM dict with a message at the end). The only difference is the 
    header type says 'tag' instead of 'commit'.
    """
    fmt = b'tag'

def tag_create(repo, name, ref, create_tag_object=False):
    """
    Creates either a lightweight tag (just a ref file) or an annotated tag (an actual GitObject).
    """
    # 1. Figure out exactly what object we are trying to tag
    sha = object_find(repo, ref)

    if create_tag_object:
        # ANNOTATED TAG: Create a new GitObject in the database.
        tag = GitTag()
        tag.kvlm = dict()
        tag.kvlm[b'object'] = sha.encode()
        tag.kvlm[b'type'] = b'commit'
        tag.kvlm[b'tag'] = name.encode()
        tag.kvlm[b'tagger'] = b'Wyag <wyag@example.com>'
        tag.kvlm[None] = b"A tag generated by wyag, which won't let you customize the message!\n"
        
        # Save the new tag object to .git/objects/ and get its new hash
        tag_sha = object_write(tag, repo)
        
        # Make the .git/refs/tags/<name> file point to the TAG OBJECT
        ref_create(repo, "tags/" + name, tag_sha)
    else:
        # LIGHTWEIGHT TAG: Don't create an object. Just make a text file 
        # in .git/refs/tags/ that directly points to the COMMIT hash.
        ref_create(repo, "tags/" + name, sha)

# ==============================================================================
# NAME RESOLUTION ENGINE (The most powerful new addition)
# ==============================================================================

def object_resolve(repo, name):
    """
    Translates human-readable names (branches, tags, HEAD, or short-hashes) 
    into absolute 40-character SHA-1 hashes.
    """
    candidates = list()
    # Regex to check if the string is made of 4 to 40 hex characters
    hashRE = re.compile(r"^[0-9A-Fa-f]{4,40}$")

    if not name.strip():
        return None

    # Case 1: The literal word "HEAD"
    if name == "HEAD":
        return [ ref_resolve(repo, "HEAD") ]

    # Case 2: Short-hash lookup (e.g., 'e69de2')
    if hashRE.match(name):
        name = name.lower()
        prefix = name[0:2] # The folder name
        path = repo_dir(repo, "objects", prefix, mkdir=False)
        if path:
            rem = name[2:] # The rest of the filename
            for f in os.listdir(path):
                # If we find a file that starts with the short hash, add it!
                if f.startswith(rem):
                    candidates.append(prefix + f)

    # Case 3: Is it a Tag?
    as_tag = ref_resolve(repo, "refs/tags/" + name)
    if as_tag: 
        candidates.append(as_tag)

    # Case 4: Is it a Branch?
    as_branch = ref_resolve(repo, "refs/heads/" + name)
    if as_branch: 
        candidates.append(as_branch)

    # Case 5: Is it a Remote Branch?
    as_remote_branch = ref_resolve(repo, "refs/remotes/" + name)
    if as_remote_branch: 
        candidates.append(as_remote_branch)

    return candidates

def object_find(repo, name, fmt=None, follow=True):
    """
    (OVERWRITTEN DUMMY FUNCTION)
    Uses object_resolve to get the hash, handles ambiguity (if a short-hash matched 
    multiple objects), and 'dereferences' tags.
    """
    sha = object_resolve(repo, name)

    if not sha:
        raise Exception(f"No such reference {name}.")

    if len(sha) > 1:
        raise Exception(f"Ambiguous reference {name}: Candidates are:\n - {'\n - '.join(sha)}.")

    # We safely have exactly one candidate
    sha = sha[0]

    if not fmt:
        return sha

    # "Follow" logic: If the user asked for a Tree, but gave us a Commit hash, 
    # we iteratively dig into the objects until we find the type they asked for.
    while True:
        obj = object_read(repo, sha)

        if obj.fmt == fmt:
            return sha

        if not follow:
            return None

        # Dereferencing
        if obj.fmt == b'tag':
            # Follow an annotated tag to its target commit
            sha = obj.kvlm[b'object'].decode("ascii")
        elif obj.fmt == b'commit' and fmt == b'tree':
            # Follow a commit to its root tree
            sha = obj.kvlm[b'tree'].decode("ascii")
        else:
            return None

# ==============================================================================
# INDEX (STAGING AREA) DATA STRUCTURES AND PARSER
# ==============================================================================

class GitIndexEntry(object):
    """
    Represents a single file entry within the Git index (staging area).
    Stores OS-level metadata to optimize file modification checks during status operations.
    """
    def __init__(self, ctime=None, mtime=None, dev=None, ino=None,
                 mode_type=None, mode_perms=None, uid=None, gid=None,
                 fsize=None, sha=None, flag_assume_valid=None,
                 flag_stage=None, name=None):
        self.ctime = ctime           # File metadata change timestamp (Seconds, Nanoseconds)
        self.mtime = mtime           # File data modification timestamp (Seconds, Nanoseconds)
        self.dev = dev               # Hardware device ID
        self.ino = ino               # OS inode number
        self.mode_type = mode_type   # Object classification (regular file, symlink, or gitlink)
        self.mode_perms = mode_perms # Standard Unix file permissions (e.g., 0o644)
        self.uid = uid               # User ID of the file owner
        self.gid = gid               # Group ID of the file owner
        self.fsize = fsize           # File size in bytes
        self.sha = sha               # 40-character hexadecimal SHA-1 object hash
        self.flag_assume_valid = flag_assume_valid
        self.flag_stage = flag_stage
        self.name = name             # Repository-relative file path

class GitIndex(object):
    """
    Data structure representing the Git index.
    Contains the format version and a collection of tracked GitIndexEntry objects.
    """
    version = None
    entries = []

    def __init__(self, version=2, entries=None):
        if not entries:
            entries = list()
        self.version = version
        self.entries = entries

def index_read(repo):
    """
    Parses the binary `.git/index` file into a GitIndex object.
    Extracts the global header and sequentially decodes each file entry's metadata and payload.
    """
    index_file = repo_file(repo, "index")

    # Handle uninitialized index
    if not os.path.exists(index_file):
        return GitIndex()

    with open(index_file, 'rb') as f:
        raw = f.read()

    # Parse 12-byte global header
    header = raw[:12]
    signature = header[:4]
    assert signature == b"DIRC" # Directory Cache identifier
    
    version = int.from_bytes(header[4:8], "big")
    assert version == 2, "Unsupported index file version. Only version 2 is supported."
    
    count = int.from_bytes(header[8:12], "big")

    entries = list()
    content = raw[12:]
    idx = 0
    
    # Process sequentially packed file entries
    for i in range(0, count):
        ctime_s = int.from_bytes(content[idx: idx+4], "big")
        ctime_ns = int.from_bytes(content[idx+4: idx+8], "big")
        mtime_s = int.from_bytes(content[idx+8: idx+12], "big")
        mtime_ns = int.from_bytes(content[idx+12: idx+16], "big")
        dev = int.from_bytes(content[idx+16: idx+20], "big")
        ino = int.from_bytes(content[idx+20: idx+24], "big")
        
        unused = int.from_bytes(content[idx+24: idx+26], "big")
        assert 0 == unused
        
        mode = int.from_bytes(content[idx+26: idx+28], "big")
        mode_type = mode >> 12
        assert mode_type in [0b1000, 0b1010, 0b1110]
        mode_perms = mode & 0b0000000111111111
        
        uid = int.from_bytes(content[idx+28: idx+32], "big")
        gid = int.from_bytes(content[idx+32: idx+36], "big")
        fsize = int.from_bytes(content[idx+36: idx+40], "big")
        
        sha = format(int.from_bytes(content[idx+40: idx+60], "big"), "040x")
        
        flags = int.from_bytes(content[idx+60: idx+62], "big")
        flag_assume_valid = (flags & 0b1000000000000000) != 0
        flag_extended = (flags & 0b0100000000000000) != 0
        assert not flag_extended
        flag_stage = flags & 0b0011000000000000
        name_length = flags & 0b0000111111111111

        idx += 62

        # Extract null-terminated relative file path
        if name_length < 0xFFF:
            assert content[idx + name_length] == 0x00
            raw_name = content[idx:idx+name_length]
            idx += name_length + 1
        else:
            print(f"Notice: Name is 0x{name_length:X} bytes long.")
            null_idx = content.find(b'\x00', idx + 0xFFF)
            raw_name = content[idx: null_idx]
            idx = null_idx + 1

        name = raw_name.decode("utf8")

        # Advance index to the next 64-bit boundary required by Git specification
        idx = 8 * ceil(idx / 8)

        entries.append(GitIndexEntry(ctime=(ctime_s, ctime_ns),
                                     mtime=(mtime_s,  mtime_ns),
                                     dev=dev,
                                     ino=ino,
                                     mode_type=mode_type,
                                     mode_perms=mode_perms,
                                     uid=uid,
                                     gid=gid,
                                     fsize=fsize,
                                     sha=sha,
                                     flag_assume_valid=flag_assume_valid,
                                     flag_stage=flag_stage,
                                     name=name))

    return GitIndex(version=version, entries=entries)

# ==============================================================================
# GITIGNORE PARSING LOGIC
# ==============================================================================

def gitignore_parse1(raw):
    """
    Parses a single line from a .gitignore file.
    Returns a tuple containing the pattern and a boolean indicating whether to ignore (True) or include (False).
    """
    raw = raw.strip()

    if not raw or raw[0] == "#":
        return None
    elif raw[0] == "!":
        return (raw[1:], False)
    elif raw[0] == "\\":
        return (raw[1:], True)
    else:
        return (raw, True)

def gitignore_parse(lines):
    """Processes a list of raw string lines from a .gitignore file into a list of parsed rules."""
    ret = list()
    for line in lines:
        parsed = gitignore_parse1(line)
        if parsed:
            ret.append(parsed)
    return ret

class GitIgnore(object):
    """
    Container for Git ignore rules, separated into global (absolute) rules 
    and directory-specific (scoped) rules.
    """
    absolute = None
    scoped = None

    def __init__(self, absolute, scoped):
        self.absolute = absolute
        self.scoped = scoped

def gitignore_read(repo):
    """
    Compiles all applicable ignore rules for the repository by reading local exclusions, 
    global user configurations, and tracked .gitignore files within the index.
    """
    ret = GitIgnore(absolute=list(), scoped=dict())

    # Process local repository exclusions
    repo_file = os.path.join(repo.gitdir, "info/exclude")
    if os.path.exists(repo_file):
        with open(repo_file, "r") as f:
            ret.absolute.append(gitignore_parse(f.readlines()))

    # Process global user exclusions
    if "XDG_CONFIG_HOME" in os.environ:
        config_home = os.environ["XDG_CONFIG_HOME"]
    else:
        config_home = os.path.expanduser("~/.config")
    global_file = os.path.join(config_home, "git/ignore")

    if os.path.exists(global_file):
        with open(global_file, "r") as f:
            ret.absolute.append(gitignore_parse(f.readlines()))

    # Process .gitignore files natively tracked within the repository index
    index = index_read(repo)
    for entry in index.entries:
        if entry.name == ".gitignore" or entry.name.endswith("/.gitignore"):
            dir_name = os.path.dirname(entry.name)
            contents = object_read(repo, entry.sha)
            lines = contents.blobdata.decode("utf8").splitlines()
            ret.scoped[dir_name] = gitignore_parse(lines)
            
    return ret

def check_ignore1(rules, path):
    """Evaluates a file path against a specific set of ignore rules using shell wildcard matching."""
    result = None
    for (pattern, value) in rules:
        if fnmatch(path, pattern):
            result = value
    return result

def check_ignore_scoped(rules, path):
    """Resolves directory-specific ignore rules by traversing up the directory tree from the target path."""
    parent = os.path.dirname(path)
    while True:
        if parent in rules:
            result = check_ignore1(rules[parent], path)
            if result != None:
                return result
        if parent == "":
            break
        parent = os.path.dirname(parent)
    return None

def check_ignore_absolute(rules, path):
    """Evaluates a file path against global, repository-wide ignore rules."""
    for ruleset in rules:
        result = check_ignore1(ruleset, path)
        if result != None:
            return result
    return False

def check_ignore(rules, path):
    """
    Main validation function to determine if a file path should be ignored. 
    Prioritizes scoped rules over absolute rules. Requires relative paths.
    """
    if os.path.isabs(path):
        raise Exception("This function requires path to be relative to the repository's root")

    result = check_ignore_scoped(rules.scoped, path)
    if result != None:
        return result

    return check_ignore_absolute(rules.absolute, path)

# ==============================================================================
# BRANCH AND TREE DATA EXTRACTION
# ==============================================================================

def branch_get_active(repo):
    """
    Reads the current active branch from the HEAD reference. 
    Returns the branch name, or False if in a detached HEAD state.
    """
    with open(repo_file(repo, "HEAD"), "r") as f:
        head = f.read()

    if head.startswith("ref: refs/heads/"):
        return(head[16:-1])
    else:
        return False

def tree_to_dict(repo, ref, prefix=""):
    """
    Recursively flattens a GitTree structure into a dictionary mapping relative 
    file paths to their respective SHA-1 blob hashes.
    """
    ret = dict()
    tree_sha = object_find(repo, ref, fmt=b"tree")
    tree = object_read(repo, tree_sha)

    for leaf in tree.items:
        full_path = os.path.join(prefix, leaf.path)
        is_subtree = leaf.mode.startswith(b'04')

        if is_subtree:
            ret.update(tree_to_dict(repo, leaf.sha, full_path))
        else:
            ret[full_path] = leaf.sha
    return ret

def index_write(repo, index):
    with open(repo_file(repo, "index"), "wb") as f:

        # HEADER

        # Write the magic bytes.
        f.write(b"DIRC")
        # Write version number.
        f.write(index.version.to_bytes(4, "big"))
        # Write the number of entries.
        f.write(len(index.entries).to_bytes(4, "big"))

        # ENTRIES

        idx = 0
        for e in index.entries:
            f.write(e.ctime[0].to_bytes(4, "big"))
            f.write(e.ctime[1].to_bytes(4, "big"))
            f.write(e.mtime[0].to_bytes(4, "big"))
            f.write(e.mtime[1].to_bytes(4, "big"))
            # The index stores these fields in 32 bits (Git truncates them too).
            # On Windows st_dev and st_ino are 64-bit values and would overflow.
            f.write((e.dev & 0xFFFFFFFF).to_bytes(4, "big"))
            f.write((e.ino & 0xFFFFFFFF).to_bytes(4, "big"))

            # Mode
            mode = (e.mode_type << 12) | e.mode_perms
            f.write(mode.to_bytes(4, "big"))

            f.write((e.uid & 0xFFFFFFFF).to_bytes(4, "big"))
            f.write((e.gid & 0xFFFFFFFF).to_bytes(4, "big"))

            f.write((e.fsize & 0xFFFFFFFF).to_bytes(4, "big"))
            # @FIXME Convert back to int.
            f.write(int(e.sha, 16).to_bytes(20, "big"))

            flag_assume_valid = 0x1 << 15 if e.flag_assume_valid else 0

            name_bytes = e.name.encode("utf8")
            bytes_len = len(name_bytes)
            if bytes_len >= 0xFFF:
                name_length = 0xFFF
            else:
                name_length = bytes_len

            # We merge back three pieces of data (two flags and the
            # length of the name) on the same two bytes.
            f.write((flag_assume_valid | e.flag_stage | name_length).to_bytes(2, "big"))

            # Write back the name, and a final 0x00.
            f.write(name_bytes)
            f.write((0).to_bytes(1, "big"))

            idx += 62 + len(name_bytes) + 1

            # Add padding if necessary.
            if idx % 8 != 0:
                pad = 8 - (idx % 8)
                f.write((0).to_bytes(pad, "big"))
                idx += pad

def rm(repo, paths, delete=True, skip_missing=False):
    # Find and read the index
    index = index_read(repo)

    worktree = repo.worktree + os.sep

    # Make paths absolute
    abspaths = set()
    for path in paths:
        abspath = os.path.abspath(path)
        if abspath.startswith(worktree):
            abspaths.add(abspath)
        else:
            raise Exception(f"Cannot remove paths outside of worktree: {paths}")

    # The list of entries to *keep*, which we will write back to the
    # index.
    kept_entries = list()
    # The list of removed paths, which we'll use after index update
    # to physically remove the actual paths from the filesystem.
    remove = list()

    # Now iterate over the list of entries, and remove those whose
    # paths we find in abspaths.  Preserve the others in kept_entries.
    for e in index.entries:
        full_path = os.path.join(repo.worktree, e.name)

        if full_path in abspaths:
            remove.append(full_path)
            abspaths.remove(full_path)
        else:
            kept_entries.append(e) # Preserve entry

    # If abspaths is empty, it means some paths weren't in the index.
    if len(abspaths) > 0 and not skip_missing:
        raise Exception(f"Cannot remove paths not in the index: {abspaths}")

    # Physically delete paths from filesystem.
    if delete:
        for path in remove:
            os.unlink(path)

    # Update the list of entries in the index, and write it back.
    index.entries = kept_entries
    index_write(repo, index)

def add(repo, paths, delete=True, skip_missing=False):

    # First remove all paths from the index, if they exist.
    rm (repo, paths, delete=False, skip_missing=True)

    worktree = repo.worktree + os.sep

    # Convert the paths to pairs: (absolute, relative_to_worktree).
    # Also delete them from the index if they're present.
    clean_paths = set()
    for path in paths:
        abspath = os.path.abspath(path)
        if not (abspath.startswith(worktree) and os.path.isfile(abspath)):
            raise Exception(f"Not a file, or outside the worktree: {paths}")
        relpath = os.path.relpath(abspath, repo.worktree)
        clean_paths.add((abspath,  relpath))

    # Find and read the index.  It was modified by rm.  (This isn't
    # optimal, good enough for wyag!)
    #
    # @FIXME, though: we could just move the index through
    # commands instead of reading and writing it over again.
    index = index_read(repo)

    for (abspath, relpath) in clean_paths:
        with open(abspath, "rb") as fd:
            sha = object_hash(fd, b"blob", repo)

            stat = os.stat(abspath)

            ctime_s = int(stat.st_ctime)
            ctime_ns = stat.st_ctime_ns % 10**9
            mtime_s = int(stat.st_mtime)
            mtime_ns = stat.st_mtime_ns % 10**9

            entry = GitIndexEntry(ctime=(ctime_s, ctime_ns), mtime=(mtime_s, mtime_ns), dev=stat.st_dev, ino=stat.st_ino,
                                  mode_type=0b1000, mode_perms=0o644, uid=stat.st_uid, gid=stat.st_gid,
                                  fsize=stat.st_size, sha=sha, flag_assume_valid=False,
                                  flag_stage=False, name=relpath)
            index.entries.append(entry)

    # Write the index back
    index_write(repo, index)

def gitconfig_read():
    xdg_config_home = os.environ["XDG_CONFIG_HOME"] if "XDG_CONFIG_HOME" in os.environ else "~/.config"
    configfiles = [
        os.path.expanduser(os.path.join(xdg_config_home, "git/config")),
        os.path.expanduser("~/.gitconfig")
    ]

    config = configparser.ConfigParser()
    config.read(configfiles)
    return config

def gitconfig_user_get(config):
    if "user" in config:
        if "name" in config["user"] and "email" in config["user"]:
            return f"{config['user']['name']} <{config['user']['email']}>"
    return None

def tree_from_index(repo, index):
    contents = dict()
    contents[""] = list()

    # Enumerate entries, and turn them into a dictionary where keys
    # are directories, and values are lists of directory contents.
    for entry in index.entries:
        dirname = os.path.dirname(entry.name)

        # We create all dictonary entries up to root ("").  We need
        # them *all*, because even if a directory holds no files it
        # will contain at least a tree.
        key = dirname
        while key != "":
            if not key in contents:
                contents[key] = list()
            key = os.path.dirname(key)

        # For now, simply store the entry in the list.
        contents[dirname].append(entry)

    # Get keys (= directories) and sort them by length, descending.
    # This means that we'll always encounter a given path before its
    # parent, which is all we need, since for each directory D we'll
    # need to modify its parent P to add D's tree.
    sorted_paths = sorted(contents.keys(), key=len, reverse=True)

    # This variable will store the current tree's SHA-1.  After we're
    # done iterating over our dict, it will contain the hash for the
    # root tree.
    sha = None

    # We go through the sorted list of paths (dict keys)
    for path in sorted_paths:
        # Prepare a new, empty tree object
        tree = GitTree()

        # Add each entry to our new tree, in turn
        for entry in contents[path]:
            # An entry can be a normal GitIndexEntry read from the
            # index, or a tree we've created.
            if isinstance(entry, GitIndexEntry): # Regular entry (a file)

                # We transcode the mode: the entry stores it as integers,
                # we need an octal ASCII representation for the tree.
                leaf_mode = f"{entry.mode_type:02o}{entry.mode_perms:04o}".encode("ascii")
                leaf = GitTreeLeaf(mode = leaf_mode, path=os.path.basename(entry.name), sha=entry.sha)
            else: # Tree.  We've stored it as a pair: (basename, SHA)
                leaf = GitTreeLeaf(mode = b"040000", path=entry[0], sha=entry[1])

            tree.items.append(leaf)

        # Write the new tree object to the store.
        sha = object_write(tree, repo)

        # Add the new tree hash to the current dictionary's parent, as
        # a pair (basename, SHA)
        parent = os.path.dirname(path)
        base = os.path.basename(path) # The name without the path, eg main.go for src/main.go
        contents[parent].append((base, sha))

    return sha

def commit_create(repo, tree, parent, author, timestamp, message):
    # Note: for the timestamp argument, you must provide a datetime object.
    commit = GitCommit() # Create the new commit object.
    commit.kvlm[b"tree"] = tree.encode("ascii")
    if parent:
        commit.kvlm[b"parent"] = parent.encode("ascii")

    # Trim message and add a trailing \n
    message = message.strip() + "\n"
    # Format timezone
    offset = int(timestamp.astimezone().utcoffset().total_seconds())
    hours = offset // 3600
    minutes = (offset % 3600) // 60
    tz = "{}{:02}{:02}".format("+" if offset > 0 else "-", hours, minutes)

    author = author + " " + str(int(timestamp.timestamp())) + " " + tz

    commit.kvlm[b"author"] = author.encode("utf8")
    commit.kvlm[b"committer"] = author.encode("utf8")
    commit.kvlm[None] = message.encode("utf8")

    return object_write(commit, repo)
