# Bug report, audit of 26 December 2026

33 bugs were found and fixed. Each one has a test that **failed on the code from before the audit** (commit `93818c3`) and passes now. Run them with `pytest -k audit` or search the tests for the bug number.

**P0**: data can be lost, mixed up or shown to the wrong person. **P1**: a wrong result, or lost work, in normal use. **P2**: a crash or fault in unusual use. **P3**: confusing, but harmless.

| Bug | P | What went wrong | Cause | Fix |
|---|---|---|---|---|
| 31 | P0 | With 8 people reading at once, **up to half of page reads failed** (102 of 200 in one run). Some rows came back mixed up. | Threads shared one database connection without a lock. | A lock around every statement. |
| 16 | P0 | One person's saved change could disappear when another person's action was undone. | The same shared connection: a write joined a stranger's transaction. | The lock is held for the whole transaction. |
| 04 | P0 | Farah, who works on another matter, pressed "Play next event" and got Nisha's private answer. | The story route returned the result to whoever asked. | The answer goes only to someone who may read everything its owner may read. |
| 05 | P0 | A client could erase the whole workspace with "Start over". | The route checked who was asking, but not what they may do. | Only the team can start over. |
| 06 | P0 | "Start over" also deleted a backup such as `workspace.sqlite.backup`. `vaidh watch --out var` erased the application's own workspace. | Files were deleted by a name pattern. | Only the database and SQLite's own side files are deleted. A replay refuses the application's folder. |
| 09 | P1 | A junior lawyer could replace a private document they may not read. | Only the matter was checked, not the visibility. | Both are checked. |
| 33 | P1 | A client could cancel the team's waiting reminder and propose one after the hearing. | The reminder step did not ask who was asking. | Only the legal team can set the matter's reminder. |
| 26 | P1 | When an answer was blocked for containing a secret, the secret was still in the other parts of the reply and in the saved steps. | The check read only the answer text. | The whole reply is checked, and nothing of a blocked run is returned or stored in the request. |
| 22 | P1 | A document whose id was `%` marked every matter's drafts as out of date. | The id was used inside a wildcard search. | Exact comparison. |
| 21 | P1 | If version 1 of a court notice arrived after version 2, **the old hearing date became the current one**. | The last to arrive was taken as the newest. | A lower version number is filed as history. |
| 18 | P1 | If the program died just after an approval, the approved action was never carried out. | The approval and its workflow were saved separately. | They are saved together, and the server finishes interrupted work when it starts. |
| 17 | P1 | Two programs acting on one approval: the second crashed. The database itself prevented a duplicate. | The check and the write were separate steps. | They are one transaction. |
| 19 | P1 | One damaged workflow stopped the recovery of all others, for ever. | An unexpected error escaped the recovery loop. | That workflow is marked failed, and the others go on. |
| 20 | P1 | An approval that named a document not on file was accepted. | A missing document was treated as unchanged. | It blocks the action. |
| 11 | P1 | "31 April" in a notice crashed the server. | Days were only checked to be 31 or less. | Dates are checked against the calendar. |
| 25 | P1 | One faulty specialist lost everybody's work. A request whose every step failed was called a success. | Only expected errors were caught. | The rest of the answer is kept, and the gap is named. |
| 27 | P1 | A model reply in an unexpected shape crashed the request. | The reply's shape was trusted. | It is checked. Good items are kept, bad ones are dropped, and an unusable reply becomes a marked fallback. |
| 08 | P1 | With the model server off (`openai` mode), the page showed a bare error and the request said "running" for ever. | The error was not handled. | A clear message (503), and the request is closed as failed. |
| 32 | P1 | If the model died while a new prompt was being tested, simple rules did the scoring and **an untested prompt was promoted**. | Fallback answers counted as the model's. | No promotion after any fallback. |
| 28 | P1 | A failed `vaidh ingest` destroyed the working library. | The old file was deleted first. | The new library is built beside it and swapped in at the end. |
| 01 | P1 | Malformed documents crashed the server, and an unknown visibility was not explained. | The fields had no types. | Every field is checked (422). |
| 02 | P2 | Malformed extras or a blank question crashed the request. | The same. | The same. |
| 03 | P2 | A research question that starts with "?" crashed. | An empty text was split. | The question is used as asked. |
| 07 | P2 | A fault meant for one demonstration step could hit a later, real write. | The fault stayed armed. | It is always disarmed. |
| 10 | P2 | The same version sent again with different words was silently ignored. | Only the version label was compared. | It is refused with a reason (409), and the first text is kept. |
| 13 | P2 | A request of any size was read into memory. | There was no limit. | 2 MB (413). |
| 14 | P2 | Pages had no protective browser headers. | They were never set. | Content policy, no framing, no type guessing. |
| 15 | P2 | An unexpected fault gave a bare "Internal Server Error". | There was no handler. | A short message for the reader. The details stay in the server window. |
| 23 | P2 | "14:30" was not read as a time. A hearing with no time was shown as midnight. | Only AM/PM was known. | Both are read, and a missing time is called missing. |
| 24 | P2 | After the call limit was reached, other steps went on working in the background. | The error returned before they ended. | All steps end first. |
| 30 | P2 | Every request opened the model cache again and left closing it to chance (up to 114 open files). | One connection for each client. | One for the whole program. Open files now stay between 15 and 30. |
| 12 | P3 | Unknown policies and prompt names were accepted or answered with "200 OK". | They were not checked. | 422, with the allowed values. |
| 29 | P3 | Commands without the dataset printed a long Python error. | There was no check. | One sentence that says what is missing. |

## A false alarm during the fixes

The first version of the fix for bug 26 blocked a normal answer to the client. It compared field names such as "label amount received" as if they were secret words. The existing story tests caught it. Only the words inside the values are compared now.

## Seen and left as they are

These are recorded in [LIMITATIONS.md](LIMITATIONS.md): no sign-in, one request at a time, slow answers after several very long documents, and deleted memories that remain in old request records.
