# Prototype generation and delivery

For new builds with a live provider, AgentForge turns the approved planning scope into browser journeys. Every acceptance criterion must have a journey. The renderer builds a self-contained HTML preview with named screens, navigation, Back, controls, and sample data. The offline mock provider retains the development renderer.

## Choosing behavior

The journey designer can attach local_actions to click targets. Use the same target for the same control across journeys. Each binding specifies a button, fields, a result target and an operation. The optional collection name separates records by dataset. Without a name, the list starts with the full set of plan samples. A named list starts with rows prefixed by its name followed by a colon, such as "Equipment: Camera · 4".

| Operation | Field order and behavior |
| --- | --- |
| add | All required values in display order. Set unique_key=true to reject repeated first-column identifiers |
| search | Case-insensitive substring match for every supplied value |
| reset | Clear filter fields and show the full list |
| update | Existing unique first-column key followed by all replacement columns |
| delete | Exact first-column key. Ambiguous matches leave the list unchanged |
| sum, average, product | Numeric fields. The displayed result uses at most two decimal places |

These interactions run in memory. Refresh clears preview changes. Calculations are illustrative and use browser floating-point arithmetic. The application must implement the required domain precision, authentication, authorization, integrations and durable storage separately.

For behavior outside these operations, the implementation agent supplies JavaScript for the missing controls. A compatible classifieds plan can still use the specialized component library. Large custom builds and timeout retries can generate independent groups separately. Groups that share targets stay together. Completed scripts are checkpointed on the current job. Feedback and browser repair see the combined behavior.

## Verification

Before review, the isolated browser checks planned navigation and executes each journey in a fresh session on desktop and mobile. A failed check blocks readiness. After user approval the engineering runner verifies the reviewed HTML digest and criterion coverage before clearing generated source folders. It packages the reviewed HTML and acceptance contract in the application's docs directory. The compiled application must pass the approved journeys. A journey marked persists_record also requires a successful API write and a fresh browser context that verifies the record using after_reload steps.

From backend, run the following with the isolated Docker runtime available.

    python -m pytest -q tests/test_hybrid_preview.py tests/test_hybrid_pipeline.py tests/test_authored_prototype.py tests/test_prototype_readiness.py

The deterministic tests substitute model responses. They exercise the generated artifacts and browser checks without measuring live provider availability or the quality of every possible requirement.

## Unique identifiers and browser state

The planning agent accepts structured sample rows and stores them as text. The custom script generator sees matching plan examples for each journey. It must distinguish existing records from examples used to create new entries. Browser fixtures start fresh and cannot rely on local storage. Persistence checks run against the compiled application.

The database agent can set unique_key on a string or text field for an identifier that must be unique across the whole table. New generated databases use an index on lower(trim(column)). The generated create and update routes reject blanks and return HTTP 409 on uniqueness conflicts. Use a separate active-record table or a domain-specific constraint when historical rows can repeat an identifier. Existing databases require an explicit migration. SQLite case folding is limited for non-ASCII text.

The Studio Loans regression covers duplicate checkout, lookup, return, correction and reloading a saved record. Run it offline with Docker available.

    python -m pytest -q tests/test_lending_preview.py tests/test_lending_live.py::test_replay_lending_design

The replay uses the saved Studio Loans plan and unmodified browser journeys. It fails if the implementation agent calls a script model. Compatible two-field checkout flows use an in-memory active list. The compiler reads identifiers and borrowers from labeled plan records and excludes identifiers reserved for creation. Additional operations or ambiguous bindings fall back to custom authoring. Production persistence and access control remain separate application checks.

For an opt-in live check, set VERIFY_LENDING=1 and run tests/test_lending_live.py. VERIFY_DEVELOPMENT_ROUTES=1 additionally permits configured NVIDIA Build development routes when free_nvidia_build is enabled. Live checks consume configured free provider quota and stop at review.
