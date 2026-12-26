# Security audit, 26 December 2026

This adds to the earlier [SECURITY_REVIEW.md](SECURITY_REVIEW.md), which explains what is protected and from whom. Method: reading all application code, attacking a running copy, and automated scanners.

**Result: 11 new findings, all fixed. No known critical or high finding is open, except that there is no real sign-in.** That one is accepted for a demonstration on one computer, and it means **VAIDH must not be put on a network or used for real client files**.

| Severity | Finding | How it was reproduced | Impact | Fix | Bug |
|---|---|---|---|---|---|
| **High** | The story route showed another person's answer | As Farah, `POST /api/v1/story/next` | Private matter A text shown to a lawyer on matter B | The answer is hidden unless the reader may see everything its owner may | 04 |
| **High** | A client could erase the workspace | As Meera, `POST /api/v1/story/reset` | Loss of all work | Only the team can do it | 05 |
| **High** | A hostile document id changed other matters | Add a document with the id `%` | Drafts in every matter marked out of date | Exact comparison, and ids limited to safe characters | 22 |
| **High** | A private document could be replaced by someone who may not read it | As Arjun, send version 2 of Nisha's private memo | The trusted text is changed | Visibility is checked as well as matter | 09 |
| Medium | A blocked answer still carried the secret in its other parts | A specialist returns a reference from another matter | The block could be read around | The whole reply is checked and emptied | 26 |
| Medium | A client could cancel and move the team's reminder | As Meera, "Set a reminder at 6:00 PM on the day of the hearing" | A pending reminder cancelled. Nothing is saved without approval. | Only the legal team may | 33 |
| Medium | An approval naming an unknown document was accepted | Approve with a source that was never filed | An action resting on nothing | Blocked | 20 |
| Medium | No limit on the size of a request | Send a 4 MB body | Memory use | 2 MB | 13 |
| Medium | Unchecked fields reached the program | Numbers, lists and broken characters as fields | Crashes | Typed fields | 01, 02 |
| Low | No protective browser headers | Read the reply headers | A second line of defence was missing | Content policy, no framing, no type guessing, no storing of API replies | 14 |
| Low | Some read routes did not ask who was asking | `GET /api/v1/prompts` without a name | Prompt texts and scores visible. No client data. | Identity needed | 04 |

Each finding has a test that failed first.

## Checked, and nothing new found

| Area | Result |
|---|---|
| Approval cannot be skipped | Approval inside a chat message, by a person without the right, for changed text, and for an old document version: all blocked |
| Duplicates | Eight identical approvals at the same moment, and a lost reply followed by a killed server: one effect each time |
| Script injection | `<img onerror>` and `<script>` in a question are shown as text |
| SQL injection | Search signs and quotes in questions have no effect. Bandit marks SQL built from strings. Each place was read: only fixed fragments are joined, and values are passed separately. |
| Dependencies | `pip-audit`: no known vulnerability in 36 packages |
| Secrets | None in the repository |
| Evaluation answers | Not opened, and not named in code or tests. An automated test guards this. |

## Remaining risks

1. **No sign-in.** Anyone who can open the page can choose to be the lead lawyer.
2. Files on disk are not encrypted.
3. The last check for leaks compares words. A paraphrase would pass it. The main protection is earlier: the model never receives what the person may not read.
4. No limit on how often a person may ask.
5. A lawyer can still file a wrong paper as a court notice.
6. The API help page (`/docs`) loads its script from an outside site, so it is left out of the content policy.
7. This was done by the same tools that wrote the code. **It is not an independent review.**
