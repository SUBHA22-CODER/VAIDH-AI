# Technical decisions

Measured results for these choices are in [RESULTS.md](RESULTS.md).

| Decision | Alternative considered | Reason | Cost |
|---|---|---|---|
| Local Qwen3-4B for reasoning, Qwen3-1.7B for light work | Hosted models | No key, no client data leaves the machine, repeatable. | Slow on a CPU. A brief takes minutes. Measured experiments used these. The app now runs on Gemini, so the text of a request goes to Google. The matters are fictional. |
| Qwen3-4B, not Qwen2.5-3B | Qwen2.5-3B | In an early trial Qwen2.5-3B judged a false "always bars" claim as supported. | A larger model on the same CPU. |
| Model returns sentence numbers | Model returns quotations | In the same trial Qwen3-4B paraphrased text it presented as a quotation. | The writer can cite only sentences it was shown. |
| Plain Python orchestration | LangChain, CrewAI, AutoGen | Every step stays readable and testable. The brief allows a framework; my build plan excluded one. | More code to maintain. |
| Rules first, model second in planning | Model plans everything | A small model planned unreliably. Wording rules are instant, and unknown wording still reaches the model. | Rules need upkeep when people phrase things in new ways. |
| SQLite | Postgres and a vector database | One file, real transactions, full-text search included. 230 judgments do not need a server. | One writer at a time. |
| Keyword and vector search together | Vector only | Legal terms and case names need exact matches. | Two indexes. |
| Query vectors by feedback from keyword hits (PRF) | bge-m3 encoder | The encoder could not be downloaded here. The mean of the best keyword hits' saved vectors stands in for the query vector. | Queries that share no words with the judgments gain little. Install the `encoder` extra to use bge-m3. |
| At most two passages per judgment | Best passages overall | One long judgment filled the first eight results, and recall was 3 of 7 relevant judgments. | The recall after the fix was measured on the same questions that revealed the bug, so it is not independent evidence. |
| Effect and receipt in one transaction | Retry on error | After a lost reply, only the ledger knows what happened. | The external service here is simulated by a table. A real calendar needs its own idempotency key. |
| Authority levels for sources | Newest wins | A client's later message must not replace a court date. | The levels are set by hand. |
| Local model calls take turns | Let both servers compute at once | Two servers with four threads each on four cores nearly stopped each other, and calls timed out. | Parallel steps save less time on one computer. |
| An outage stops a measurement (strict mode) | Fall back to rules, as the application does | Fallback rows were once recorded as model results. | A failed run must be started again. |
| The kind of a document depends on who adds it | Trust the kind that is sent | A client could label a message "court notice" and change the hearing date. | Only the team can add a court document. |
| A brief opens with words built by code | Open with the model's summary | A real model wrote that Aster must prove the invoice was settled, which is the opposite of its case. | The opening is plainer. The model's version is shown last, marked as unchecked. |
| Lessons may only use a closed list of directives | Free-text lessons in the prompt | Free text could carry client data or instructions between matters. | Fewer kinds of learning. |

## Assumptions

The assignment says: *"Where necessary, make reasonable assumptions and document them."* These are the ones the software depends on.

| Where the brief is silent, VAIDH assumes | Why | If it is wrong |
|---|---|---|
| A newer court notice cancels every approval that names the old one. | The approval was given for other facts. | People approve again more often than needed. |
| An approval covers one exact action and the exact document versions behind it. | A small change, such as another room, is a different action. | The same. |
| Versions are numbered. `v1` that arrives after `v2` is history. | Post can arrive late. | A document with unnumbered versions is current when it arrives last. |
| One version has one text. Different words under the same label are an error, and the first text is kept. | Otherwise a quoted passage could change without notice. | The sender must use a new version label. |
| The court's date is stronger than a client's message, even a later one. | A client can misremember. | A correct client message stays "unconfirmed" until a notice arrives. |
| A date without a year takes the year of its message. | Nothing else in the file gives one. | A message sent in December about January would be read wrongly. |
| A day that does not exist, such as 31 April, is ignored. A missing time is called missing. | A guess could make someone miss a hearing. | A person must read the notice. |
| All times are Indian Standard Time. | The parties, courts and papers are Indian. | Other places need a time zone for each matter. |
| Each matter has one next hearing and one reminder, which belongs to the legal team. | The story never has two. | Two hearings in one matter need another key. |
| The calendar, tasks and outbox may be local tables. | The brief asks for no real service. | An outside service needs its own idempotency key. |
| "Not found" means not in the 230 supplied judgments. | They are the only permitted source. | Useful law outside them is missed. |
| Identity comes from a trusted sign-in. The demo uses a selector in its place, so **do not expose this server to a network**. | The brief says a login system is not required. | Anyone could choose to be the lead lawyer. |
| A "private" note may be read by lawyers with that visibility on that matter. | This is how the supplied records are marked. | Notes meant for one person need another level. |

## What did not work

- Printing indented JSON from the model wasted output tokens and sometimes cut the reply short. A compact-JSON instruction fixed it.
- A lost write reply was first recorded as a failed step. That is wrong: the write may have happened. It is now "unknown" and settled from the ledger.
- The first lesson-recall score ignored that a passage was attached, so the lesson was learned but never used. The input's shape now counts as a signal.
- The first benchmark gave the baseline fewer documents, a smaller step limit and worse error handling. It is marked invalid and was repeated.
- Three common cases failed only on field names. The names were added for both systems, and the scores before and after are both kept.
- The checker's time limit killed the adapter but not its worker process, which kept the model busy during the next case. The worker now stops with its parent.
- The memory scorer compared dates as text and marked right answers wrong. It penalised the rolling summary most, a method I had expected to lose. Fixed, and the saved answers were scored again.
- Recall was limited to 12 facts, so a fact could vanish without a word. The token budget now decides, and reports what it dropped.
- In the Task 1 comparison the single agent was not told the allowed search options, and failed for that reason. Fixed and repeated.
- "18 April" in a client's message has no year, so the conflict with the court's date was dropped without a word. The year now comes from the message.
- A research memo on an unrelated subject used to include this matter's fact table, because every memo was treated as a brief.
