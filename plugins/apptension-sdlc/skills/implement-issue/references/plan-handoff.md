# Working from a Plan handoff

Read when the plan comes from the ticket's Plan handoff comment, not
from a gate run in this session.

The handoff holds every part, whoever posted it. Work from its recorded
track. By its track body:

| Track body | Do |
|---|---|
| Approved plan (design track) | Work from its approved text. When an execution skill expects a file on disk, write the approved plan (and any written spec) after step 3 cuts the branch as step 6 describes |
| Direct-track reason or micro-track named surface | Work from the ticket and that line |

The plan's **Product decisions** list travels in the track body. Step 10's
`Product decisions` row reads it from there. A handoff that holds no list
reads as none.

The plan's reversibility tier travels in the track body too. A handoff
that names none: classify the change by `plan-issue`'s `The reversibility
tier` before step 6. A `One-way door`
whose handoff holds no rollback plan stops the run: say so, and say to run
`plan-issue` on the ticket again.

Done when the handoff is read and any needed working files are written,
before step 6 starts.
