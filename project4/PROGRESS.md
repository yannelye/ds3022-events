# Progress log

Add to the entry at the end of every class, and whenever you stop working. Short lines are fine.

## Session 1 · Thu 26 Nov

- Done: Completed the original key design, local stack setup, and initial ingestion pipeline.
  - Unzipped the original project kit, committed it, and pushed it to GitHub.
  - Designed the DynamoDB keys for P1, P2, and P3.
  - Implemented the original Lambda ingestion function.
  - Implemented validation rules R1–R6 and UTC normalization.
  - Successfully processed five files containing 40 valid events and zero rejected events.
  - Verified the file processing and individual event API routes.
  - Confirmed that nonexistent events return HTTP 404.
  - Passed both starter pytest tests.
- Next: Install the provided code pack and complete the chaos experiments.
- Blocked: None.

## Session 2 · Mon 30 Nov

- Done: Completed the Session 2 checkpoint requirements, including the code pack, chaos experiments, and testing. The recorded experiments were performed on December 3.
  - Committed my original work before installing the code pack.
  - Installed the code pack, recreated the local stack, and restarted Lambda.
  - Passed all 15 live project checks and all 14 unit tests.
  - Completed C1: building count remained at 12 and file log count remained at 11.
  - Completed C4: two failed notifications entered the DLQ and were successfully redriven.
  - Completed C3: 10 valid events were stored, six invalid events were rejected, and the broken JSON file was rejected without retries.
  - Saved both required screenshots in the docs directory.
  - Temporarily disabled R3 and observed one failing test and 13 passing tests.
  - Restored R3 and confirmed that all 14 tests passed again.
- Next: Complete the README and verify the repository from a fresh clone.
- Blocked: The intentional incorrect DynamoDB table name caused infrastructure failures during C4. This was resolved by restoring the correct configuration and redriving both notifications.

## Between sessions · Tue 01 and Wed 02 Dec

- Done: No separate work recorded for this period.
- check_project.py live checks OK (n of 15): 15 of 15 on the subsequent completed code pack check.
- Next: Finish the README and submission verification.
- Blocked: None.

## Session 3 · Thu 03 Dec

- Done: Completed the README, verified all five API endpoints, performed the fresh-clone self-test, and received READY from the project checker.
  - Completed the architecture diagram and data model.
  - Compared my original key design with the provided code pack.
  - Documented all six design decisions, including the two optional decisions.
  - Recorded predictions, commands, actual results, and code references for all three chaos experiments.
  - Documented the deliberate R3 test failure and successful restoration.
  - Verified all five API endpoints using actual local API responses.
  - Confirmed that an unknown event returns HTTP 404.
  - Added an example DynamoDB item and estimated AWS costs.
  - Linked both required screenshots in the README.
  - Completed the reflection and acknowledgements.
  - Corrected the PROGRESS.md formatting so the checker recognized every session.
  - Removed unnecessary macOS .DS_Store files and updated .gitignore.
  - Committed and pushed the completed documentation.
  - Cloned my repository into a separate dp4-self-test directory.
  - Created a fresh virtual environment and installed the required dependencies.
  - Reproduced the pipeline using the README instructions.
  - Successfully processed five files containing 33 valid events and zero rejected events in the fresh clone.
  - Passed all 15 live checks and all 14 unit tests in the fresh clone.
  - Received READY with zero FIX lines in the fresh clone.
  - Stopped the self-test services and returned to the original project.
  - Ran the project checker again in the original repository and received READY with all 15 live checks and all 14 unit tests passing.
  - Confirmed that the dead-letter queue was empty.
  - Verified that all required README headings, screenshots, progress entries, and Git hygiene checks passed.
- Next: Complete the rubric self-assessment and checkpoint checklist, commit and push the final documentation, create and verify the dp4-submit tag, and submit the repository link and rubric.
- Blocked: None.