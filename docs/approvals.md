# Human approvals

A gate is a point where CodeConductor stops and waits for a person. The rule
behind all of them: **silence is never approval**. A missing decision blocks the
operation — it does not time out into a yes.

## Gates

| Gate | `ApprovalType` | Blocks |
|---|---|---|
| Specification | `specification` | starting the investigation |
| Implementation plan | `implementation_plan` | starting to edit |
| Review outcome | `release` | proceeding after review |
| Commit | `commit` | creating any commit |
| Push | `push` | publishing the branch |

Commit and push are **separate**. Approving a commit never authorizes a push.
Deciding "this change is correct" and deciding "this change should leave the
machine" are different decisions, often minutes or days apart, and the second
one is the irreversible one.

## What a decision records

`ApprovalRecord` carries the workflow id, the approval id, the type, the
decision, who decided, when, and an optional comment. `ApprovalRequest` carries
the message, the stage and the related artifacts — the diff, the tests, the
review — so nobody approves something they cannot see.

## How enforcement works

`WorktreeManager.commit()` and `.push()` both require a matching record and
refuse it when:

- there is no record at all;
- the record belongs to a different workflow;
- the record authorizes a different operation;
- the decision is `rejected`.

```python
# Refused: no human has decided.
await manager.commit(handle, message="fix: …", workflow_id=run_id, approval=None)
# ApprovalRequiredError: A human commit approval is required …

# Refused: a commit approval does not authorize a push.
await manager.push(handle, workflow_id=run_id, approval=commit_approval)
# ApprovalRequiredError: Approval … authorizes commit, not push.
```

Agents cannot bypass this, because agents cannot commit at all: `git commit`,
`git push`, `git reset`, `git checkout`, `git rebase` and `git clean` are denied
to every role at the provider level, and CodeConductor performs the commit
itself only once a record exists.

`tests/test_worktree.py` and `tests/test_e2e_real.py` both assert the blocked
paths, so a regression that silently allowed a commit would fail the suite.

## Premium authorization

Choosing a premium model is also a human decision. The router returns
`escalation_required = true` for a premium tier unless the request carries
`premium_authorized`, and the budget ledger raises
`PremiumApprovalRequiredError` once the configured allowance is spent.

## Why push stays separate

A commit is local and reversible. A push is neither: it reaches a shared remote,
may trigger CI, may notify people, and cannot be fully retracted. CodeConductor
therefore treats it as its own decision with its own record — and never performs
it as a side effect of anything else.
