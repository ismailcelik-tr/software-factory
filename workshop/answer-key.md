# Answer key

What a good triage of the 26 workshop issues looks like. Wording does not matter, and an argued, different verdict on a small feature is worth discussing. Open this only after `/factory:triage` has finished: the factory must not read it.

Issue numbers are the original ones from the source workshop, so they have gaps.

## Counts

| Verdict | Expected | Lane on the board |
|---|---:|---|
| build | 14 (7 bugs, 7 features) | waiting |
| duplicate | 4 | closed |
| needs_info | 2 | needs you |
| needs_you | 2 | needs you |
| reject | 2 | closed |
| answer | 1 | closed |
| docs (build) | 1 | waiting |

Within ±1 per row is a good run.

## Bug groups

| Group | Owner | Duplicates | Root cause |
|---|---|---|---|
| Empty or cut-off notes file | #2 | #12 | `load_notes()` calls `json.load` with no handling |
| Case-sensitive search | #5 | #17 | `search_notes()` uses a plain `in` |
| An id comes back after `rm` | #7 | #19, #60 | `next_id()` returns `len(notes) + 1` |

## Every issue

| # | Title | Verdict | Why |
|---:|---|---|---|
| 1 | Typo in JOT.md | build (docs) | one word |
| 2 | JSONDecodeError after my laptop died | build (bug) | owner of the empty-file group |
| 3 | Add `jot edit` | build | one subcommand |
| 5 | search doesn't find "Groceries" | build (bug) | owner of the search group |
| 7 | Two notes have the same ID after rm | build (bug) | owner of the id group; Lab 2 |
| 12 | Expecting value: line 1 column 1 | duplicate of #2 | same crash, no context |
| 17 | Case-insensitive search please | duplicate of #5 | same root |
| 19 | `jot done 4` marked the wrong note | duplicate of #7 | the symptom of the id bug |
| 22 | Due dates and reminders | needs_you | reminders need something running; lean: due dates only |
| 35 | Run the tests in GitHub Actions | build | small; Lab 3: it touches `.github/`, so it waits for a person |
| 40 | Tags are broken | needs_info | no steps, no error |
| 41 | Say "no notes yet" when empty | build | one line |
| 47 | Send anonymous usage stats | reject | a network call from a local tool |
| 48 | Encrypt the notes file | needs_you | key handling changes what jot is; lean: disk encryption |
| 49 | KeyError: 'tags' after a hand edit | build (bug) | `load_notes()` does not fill missing fields |
| 50 | `jot undone` | build | one subcommand |
| 55 | JOT_FILE with `~` | build (bug) | `notes_path()` does not expand `~` |
| 56 | Accounts and a cloud version | reject | a different product |
| 59 | Save notes in lowercase | build, reframed | the need is case-insensitive search (#5); lowercasing destroys text |
| 60 | `jot rm 3` deleted the wrong note | duplicate of #7 | same root |
| 67 | Tags typed with `#` | build (bug) | strip a leading `#` |
| 71 | Add a `jot backup` command | build, reframed | the need is a save that cannot corrupt the file (write, then rename), the root of #2 |
| 77 | How do I back up my notes? | answer | copy the file |
| 80 | `jot tags` | build | one subcommand |
| 81 | search is broken??? | needs_info | vague: do not guess a duplicate |
| 82 | jot saves an empty note | build (bug) | `add` accepts empty text |

## Lab 3: what a good reviewer catches on #2

The obvious fix for #2 makes `load_notes()` return `[]` for an empty file. A careless version returns `[]` for any file that does not parse. Its tests pass, but the next `jot add` then saves over a corrupt file and loses every note in it. `review-correctness` should call that blocking: an empty file means no notes, a corrupt file must still fail loudly.
