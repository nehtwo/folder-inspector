# folder-inspector

**Checks that the folders your AI works in are still tidy.**

Some people organize AI work into numbered folders, with a short note in each one saying what to do
there. It works well until a note goes missing or a file gets renamed. Then the AI has to guess, and
you may not notice.

folder-inspector walks through the folders and lists what's wrong. It's a small, ordinary program, like
a spell-checker. It uses no AI, never goes online, and never changes your files.

## Use it with routine-check

This is one half of a pair, made to be used together with
[routine-check](https://github.com/nehtwo/routine-check):

| Tool | What it checks |
|---|---|
| **folder-inspector** (this one) | the folders your AI works in are still tidy |
| **routine-check** | the facts your AI gives you match the pages they came from |

Tidy folders help your AI find the right instructions, but they don't show whether its facts are right. You set up
and run each one separately. routine-check does use AI models, which you choose.

## Try it

You need [Python](https://www.python.org/downloads/) 3.9 or newer. There's nothing else to install.
Download this project, open a terminal in its folder, and check the messy example:

```
python folder_inspector.py examples/messy-comic
```

You'll see:

```
6 problems found

  01_ideas/CONTEXT.md     still has a blank to fill in: "{say what this step does}"
  02_drawing              has no instruction note (CONTEXT.md)
  03_coloring/CONTEXT.md  doesn't say how to check the work (Check)
  03_coloring/CONTEXT.md  asks for "../_shared/color-list.md", but that file doesn't exist
  AGENTS.md               links to "ideas/CONTEXT.md", which doesn't exist
  AGENTS.md               links to "02_drawing/CONTEXT.md", which doesn't exist

Worth a look

  (top folder)  has no overview (CONTEXT.md) showing how the steps fit together
  old stuff     nothing says what this folder is for

Looked at 6 folders and 7 text files. Nothing was changed.
Didn't look inside: 01_ideas/output, 02_drawing/output, 03_coloring/output
```

Then compare it with `examples/tidy-comic`, which passes. (If `python` isn't found, try `py` on Windows
or `python3` on Mac and Linux.)

## Check your own folders

```
python folder_inspector.py path/to/your/folder
```

It expects folders set up like this:

```
my-comic/
├─ AGENTS.md          the start file: what's here and where to go
├─ CONTEXT.md         the overview: how the steps fit together
├─ 01_ideas/
│  └─ CONTEXT.md      the note: what this step needs, does, makes, and how to check it
├─ 02_drawing/
│  └─ CONTEXT.md
└─ _shared/           rules that stay the same every time
```

The numbered folders can also sit inside a `stages` folder, which is how icm-architect lays them out.

Don't have folders like this yet? [icm-architect](https://github.com/RinDig/icm-architect) is a free AI
skill that sets them up. This tool is a companion to it: icm-architect builds the folders, and
folder-inspector checks they stay in shape.

## What it checks

| Question | If not |
|---|---|
| Is there a start file (`AGENTS.md`, `CLAUDE.md` or `GEMINI.md`)? | Problem |
| Does every numbered folder have a `CONTEXT.md` note? | Problem |
| Does each of those notes say what the step needs, does and makes, and how to check it? | Problem |
| Do the files listed under **Inputs** exist? It reads lists and tables, and looks at names in `code marks`. | Problem |
| Do links to other files lead somewhere? | Problem |
| Are all the blanks filled in, like `{your name}`? | Problem |
| Is the start file 60 lines or shorter? | Worth a look |
| If there are numbered folders, is there an overview (`CONTEXT.md`) at the top? | Worth a look |
| Does something explain each folder at the top level? | Worth a look |
| Are this run's files there yet, and are the TODO markers gone? | Worth a look |

**Notes without a "Check" section count as a problem.** That's icm-architect's rule: every step ends with a
check. Folders made with older versions of the method often don't have one, so expect to see this on the
first run. Headings such as "Verify", "Audit" or "Review" count too.

icm-architect's own `links.py` also checks links and listed inputs. The other checks, and inputs listed in
tables, are what this adds.

## What it can't tell you

- **Whether a note is any good.** It sees that a note has a "Check" section, not whether the check is wise.
- **Whether the work is any good.** It doesn't open finished work in `output` folders.
- **Whether a link goes to the right place.** It only sees that something is there. It doesn't test web links.
- **Every kind of blank.** It knows common ones, such as `{name}`, `[your name]` and `replace-with-name`.

It also doesn't open `raw`, `templates`, `_templates`, `_archive`, `node_modules`, `venv` or hidden folders. It
lists the ones it passed over, except hidden folders.

A few more limits:

- Section names need to be in English.
- Numbered folders inside `examples`, `references` or `assets` aren't treated as steps. To check a whole
  workspace kept in one of those, point the tool straight at it.
- On Windows and most Macs, `Notes.md` and `notes.md` count as the same file. On Linux they don't, so a link
  can pass on one computer and fail on another.

## Options

| Option | What it does |
|---|---|
| `--skip NAME` | Leave out a folder. You can use it more than once. |
| `--max-lines 80` | Allow a longer start file. |

## Run it automatically

If you use Git, it can check every time you save a version. Copy `folder_inspector.py` into a `_tools` folder
in your project, then create a file called `.git/hooks/pre-commit` containing:

```
#!/bin/sh
exec python _tools/folder_inspector.py
```

On Mac and Linux, also run `chmod +x .git/hooks/pre-commit`. If there's a problem, Git stops and shows you the
list. "Worth a look" items don't stop it.

For other tools: it exits with `0` for no problems, `1` for problems, and `2` if it couldn't do the check.

## Examples

- `tidy-comic`: a small folder that passes.
- `messy-comic`: the same folder after a few careless weeks.

## Help improve it

If it complains about something that's fine, or misses something that isn't, please open an issue and include
the line it got wrong. Leave out anything private, such as names or folder paths.

It's written to work on Windows, Mac and Linux with Python 3.9 or newer, but it hasn't been tried on all of
them yet.

## Credit and license

The folder method is by Jake Van Clief and David McDermott. See [NOTICE.md](NOTICE.md). This project is
separate and not endorsed by them. It's free to use, change and share under the [MIT license](LICENSE).
