# Regression tests added by the audit

| File | What it covers |
|---|---|
| `tests/integration/test_audit_api.py` | Faults reached through the web API |
| `tests/failure/test_audit_faults.py` | Faults in the database, workflows, documents, model replies and command line |
| `tests/integration/test_evaluation.py` | Two added tests for the prompt optimiser |

Every bug number in [BUG_REPORT.md](BUG_REPORT.md) is written beside its test. To see the tests for one bug:

```bash
grep -rn "BUG-21" tests
```

**How it was checked.** The new test files were copied onto the old code and run there. A test for each bug failed. On the present code they pass.

Five added tests passed on the old code too. They confirm behaviour that was already right, and are not counted as bug tests:

- the person who asked a story question sees the answer
- a lost reply leaves work that can be finished
- eight identical approvals at the same moment save one effect
- a full disk saves nothing, and the action can run later
- a prompt that fixes one example and breaks others is rejected

No older test was removed or weakened.
