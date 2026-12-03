# Event-Driven Badge Access Pipeline

**Author:** Yannely Escalante Ruiz

**DS 3022 Data Project 4, Fall 2026**

## How to run

Clone the repository and navigate to the project folder:

```bash
git clone https://github.com/yannelye/ds3022-events.git
cd ds3022-events/project4
```

### Terminal 1: Work

Create and activate the virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install boto3 "moto[server]" chalice pytest
```

### Terminal 2: Emulator

From the project4 directory:

```bash
source .venv/bin/activate
moto_server -p 9324
```

Return to the Work terminal and create the stack:

```bash
python kit/stack.py create
```

### Terminal 3: Lambda

From the project4 directory:

```bash
source .venv/bin/activate
python kit/local_lambda.py
```

### Terminal 4: API

From the project4 directory:

```bash
source .venv/bin/activate
cd access-events
chalice local --stage local --port 8000
```

### Upload files

In the Work terminal:

```bash
python kit/doors.py normal --files 5
```

The Lambda terminal should display successful REPORT lines as the files are processed.

Check the file processing results:

```bash
curl -s http://127.0.0.1:8000/files | python -m json.tool
```

### Run the project checker

```bash
python kit/check_project.py
```

### Run the tests

```bash
cd access-events
python -m pytest -q
cd ..
```

Keep the emulator, Lambda, and API terminals running while testing the pipeline.

## Architecture

```text
Badge Reader JSON Files
          |
          v
S3 Bucket: ds3022-access-events
          |
          | ObjectCreated trigger (.json)
          v
Lambda: on_file
          |
          v
Validation and UTC Normalization
          |
          +---- Valid events ----> DynamoDB: access
          |
          +---- File status -----> DynamoDB: file_log

                    Both tables
                         |
                         v
                     REST API
                         |
          +--------------+---------------+
          |              |               |
       Buildings       Users          Events
          |
      After-hours

File processing logs are available through /files.

Error path:

Data error
    -> Record rejection
    -> Return normally

Infrastructure error
    -> Raise exception
    -> Retry up to 3 total attempts
    -> Dead-letter queue (access-file-dlq)
    -> Fix underlying problem
    -> Redrive
    -> Process file successfully
```

Badge readers upload JSON files to the S3 bucket, which triggers the `on_file` Lambda function. The function validates the events, normalizes timestamps to UTC, and stores valid events in DynamoDB. Processing results and rejection reasons are recorded in the `file_log` table, while the REST API provides access to the stored information.

The S3 trigger is defined on line 26 of `access-events/app.py` and only processes files with a `.json` extension.

## Data model

The pipeline uses a DynamoDB table named `access` with a composite primary key consisting of two string attributes: `PK` and `SK`.

### Original key design

My original design from Session 1 was:

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | access | BUILDING#A01#2026-12-01 | TIME#2026-12-01T08:15:23Z#event_id | Query (ascending) |
| P2 user, newest first | access | USER#mst3k | TIME#2026-12-01T08:15:23Z#event_id | Query (descending) |
| P3 one event | access | EVENT#event_id | DETAIL | GetItem |

### Final key design

After installing the November 30 code pack, the pipeline uses the following key design:

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | access | BLDG#A01#2026-12-01 | 2026-12-01T08:15:23Z#event_id | Query (ascending) |
| P2 user, newest first | access | USER#mst3k | 2026-12-01T08:15:23Z#event_id | Query (descending) |
| P3 one event | access | EVENT#event_id | EVENT | GetItem |

Each valid event is stored as three items, allowing all three access patterns to be answered without scanning the access table. The timestamp provides chronological ordering, while the event ID prevents key collisions between different events occurring at the same time.

The `file_log` table uses `file_key` as its partition key and records the processing timestamp, status, number of valid events, number of rejected events, and rejection reasons.

### Example item

The following example shows how an event returned by my API is represented as a building-access item using the final key design:

```json
{
    "PK": "BLDG#J10#2026-11-02",
    "SK": "2026-11-02T23:10:00Z#J10-11-20261102231000-c009",
    "event_id": "J10-11-20261102231000-c009",
    "building_code": "J10",
    "building_door_id": "11",
    "user_identity": "chk1a",
    "access_time": "2026-11-02T23:10:00Z",
    "result": "granted"
}
```

The same event also has a user-access item with `PK = USER#chk1a` and an individual-event item with `PK = EVENT#J10-11-20261102231000-c009` and `SK = EVENT`.

The API removes the internal partition and sort keys before returning the event, as implemented in lines 33–35 of `chalicelib/model.py`.

## Design decisions

**1. Keys.**

The building and date partition key supports P1, the user partition key supports P2, and the event ID partition key supports P3 without requiring a Scan. Each valid event requires three item writes, which increases storage and write costs but makes retrieving information more efficient. The starting design using `event_key` and `access_time` was not enough because it did not directly support queries by building and day or by user. My original design and the provided code pack use the same general approach, but the code pack uses `BLDG#` instead of `BUILDING#`, removes the `TIME#` prefix, and uses `EVENT` instead of `DETAIL` for the individual-event sort key.

**2. Hot partitions.**

At 08:30 on a Monday, the partition for a busy academic building on that date would likely receive the most writes because many students would be entering the building for classes. Including the date in the partition key prevents all historical events for a building from accumulating under one partition key, although it does not eliminate traffic spikes within a single day. If the university had 100 times more readers, I would consider write sharding to distribute traffic across multiple partitions, although this would make building queries more complicated.

**3. Idempotency.**

Two identical events generate the same partition and sort keys because the keys are based on normalized event information rather than the file name (`model.py`, lines 24–29). Re-uploading a file overwrites the same three event items and updates the existing file log, while a reader retry with a different file name overwrites the event items but creates a new file log. An event repeated inside one file is handled by deterministic keys and `batch_writer(overwrite_by_pkeys=["PK", "SK"])` on line 38 of `app.py`. In C1, I confirmed this behavior when the building count remained at 12 and the file log count remained at 11 after uploading the same file twice.

**4. Data errors vs infrastructure errors.**

Data errors are recorded without raising an exception because retrying the same invalid data would not fix the problem, as demonstrated in C3 when six invalid events and a broken JSON file were rejected without retries. Infrastructure errors are allowed to raise exceptions because the underlying problem may be temporary or fixable. In C4, changing the DynamoDB table name caused both files to fail three times and enter the dead-letter queue. After correcting the table name and redriving the files, all nine valid events were successfully processed.

**5. Time.**

I store timestamps in UTC so that events from different time zones can be compared consistently and placed in the correct building partition. For example, an event at `2026-11-16T00:30:00+01:00` becomes `2026-11-15T23:30:00Z`, meaning it belongs to the November 15 partition rather than November 16. Lines 11–16 and 43 of `validate.py` normalize the timestamp, while line 25 of `model.py` extracts the UTC date. Late events are therefore stored under the correct date because the partition key is based on the event's normalized access time rather than the time the file arrives.

**6. Cost and limits.**

At one million events per day with 50 events per file, the pipeline would receive 20,000 files per day, resulting in 600,000 initial Lambda invocations and 90.6 million DynamoDB item writes per 30-day month, including file logs. Assuming standard on-demand DynamoDB pricing of $0.625 per million write request units in US East (N. Virginia), items no larger than 1 KB, and no retries, the estimated monthly write cost is $56.625. Assuming Lambda uses 128 MB of memory, runs for 100 milliseconds per invocation, and uses x86 pricing, the estimated Lambda cost is $0.12 for requests plus $0.125 for execution before free-tier allowances, giving an estimated combined cost of $56.87 per month. I would consider moving away from Lambda if the workload required continuously running workers, execution beyond Lambda's 15-minute limit, or sustained processing where containers or a streaming system would be more cost-effective.

Cost calculation:

| Measurement | Monthly amount |
|---|---:|
| Badge events | 30,000,000 |
| Files | 600,000 |
| Initial Lambda invocations | 600,000 |
| Event item writes | 90,000,000 |
| File log writes | 600,000 |
| Total item writes | 90,600,000 |
| Lambda execution GB-seconds | 7,500 |

| Service | Calculation | Estimated cost |
|---|---|---:|
| DynamoDB writes | 90.6 × $0.625 | $56.625 |
| Lambda requests | 0.6 × $0.20 | $0.12 |
| Lambda execution | 7,500 × $0.0000166667 | $0.125 |
| Total | Before free-tier allowances | $56.87 |

These are illustrative estimates, not measured AWS deployment costs. They exclude storage, reads, S3 requests, API Gateway, logging, retries, and other charges. The assumed Lambda execution duration and memory allocation are not based on a production benchmark.

Pricing references:

- AWS Lambda Pricing: https://aws.amazon.com/lambda/pricing/
- Amazon DynamoDB Pricing: https://aws.amazon.com/dynamodb/pricing/on-demand/

## Chaos round

| Card | Prediction | What I did | Numbers before → after | Explanation |
|---|---|---|---|---|
| C1 Same file twice | I expected the building count and file log count to remain unchanged, with two successful Lambda REPORT lines. | Ran `python kit/doors.py normal --files 1`, followed by `python kit/doors.py again uploads/F06-29/20261203T210729-d358.json`. | F06 on 2026-12-03: 12 → 12 events. File rows: 11 → 11. Lambda REPORTs: 1 → 2. Processing timestamp: 21:07:29 → 21:09:16 UTC. | Lines 24–29 of `model.py` generate deterministic keys. Lines 38–41 of `app.py` write the items using those keys, and lines 49–50 use the file key to overwrite the existing file log. |
| C4 Broken config, DLQ, redrive | I expected a ResourceNotFoundException, three attempts per file, and two events in the dead-letter queue. After correcting the configuration and redriving the files, both should process successfully. | Changed `ACCESS_TABLE` from `access` to `acess`, restarted Lambda, and ran `python kit/doors.py normal --files 2`. Checked the DLQ, restored the table name, restarted Lambda, and ran `python kit/redrive.py --go`. | DLQ: 0 → 2 → 0. Both files failed three times before recovery. Two files redriven successfully. H08: 5 valid events. G07: 4 valid events. Total file rows: 11 → 13 after recovery. | Line 18 of `app.py` reads the configured table name. The batch writer on lines 38–41 allows infrastructure exceptions to propagate, triggering retries in the local Lambda runner. Correcting the configuration allowed both files to be processed successfully. |
| C3 Bad rows and invalid JSON | I expected the mixed file to be marked partial with 10 valid and 6 rejected events. The invalid JSON file should be marked rejected without retries. | Ran `python kit/doors.py bad` and `python kit/doors.py broken`. Inspected both file records through `/files`, checked the Lambda logs, and checked the DLQ using `python kit/redrive.py`. | File rows: 13 → 15. Mixed file: partial, 10 valid and 6 rejected. Broken file: rejected, 0 valid and 1 recorded rejection. Both files completed on attempt 1. DLQ: 0 → 0. | Line 37 of `app.py` separates valid and invalid events, and lines 42–43 record the resulting status. Lines 30–35 catch JSON parsing errors, record the rejection, and return normally. Retrying invalid data would not solve the problem. |

### C1 observations

The file `uploads/F06-29/20261203T210729-d358.json` contained 12 valid events and no rejected events. Both Lambda invocations successfully processed the same file on attempt 1.

The building count remained at 12, and the total number of file log rows remained at 11. The file's `processed_at` timestamp changed from `2026-12-03T21:07:29+00:00` to `2026-12-03T21:09:16+00:00`.

These results matched my prediction and demonstrated that the pipeline is idempotent when the same file is uploaded again.

### C4 observations

The two files uploaded while the configuration was broken were:

- `uploads/H08-68/20261203T211837-3a47.json`: 5 events.
- `uploads/G07-19/20261203T211837-f33d.json`: 4 events.

Both files produced a `ResourceNotFoundException` because the configured DynamoDB table did not exist. Lambda attempted to process each file three times, with approximately 10 seconds between attempts, before sending both notifications to the dead-letter queue.

After restoring the correct table name, I ran:

```bash
python kit/redrive.py --go
```

The redrive command reported:

```text
Moved 2. Left in access-file-dlq: 0
```

Both files were successfully processed at 21:21:10 UTC, with nine valid events in total and no rejected events. The number of file log rows increased from 11 before the experiment to 13 after recovery.

During the failure stage, my API request did not return valid JSON, so I could not verify the intermediate file log count. After recovery, the API returned the expected 13 rows.

Without the dead-letter queue, the failed notifications could have been lost after the final retry, requiring another way to identify and reprocess the original S3 files.

![Lambda terminal during card C4](docs/chaos-c4.png)

### C3 observations

The mixed file was:

`uploads/F06-25/20261203T212706-ba78.json`

It contained 16 events, of which 10 were valid and six were rejected. The file was marked `partial`, and the following rejection reasons were recorded:

| Rule | Rejection reason |
|---|---|
| R1 | missing user_identity |
| R2 | unknown building |
| R3 | door not 10-69 |
| R4 | bad user_identity |
| R5 | access_time in the future |
| R6 | result not granted/denied |

The broken file was:

`uploads/C03-31/20261203T212713-a34e.json`

It was marked `rejected` with zero valid events and one recorded rejection. The recorded error was:

```text
not JSON: Unterminated string starting at: line 18 column 22 (char 476)
```

The Lambda terminal confirmed the following results:

| File | Status | Attempt | Processing time |
|---|---|---|---|
| Mixed file | partial | 1 | 33 ms |
| Broken JSON file | rejected | 1 | 22 ms |

The file log count increased from 13 to 15, and the dead-letter queue remained empty. Neither file required retries. These results matched my prediction and demonstrated that the pipeline can distinguish invalid input from infrastructure failures and handle them differently.

## API

The following examples were collected from my running local API. Long responses have been shortened to show representative events.

### 1. Building access

```bash
curl -s "http://127.0.0.1:8000/buildings/F06/access?date=2026-12-03"
```

Shortened response showing the first of 22 events:

```json
{
    "building_code": "F06",
    "date": "2026-12-03",
    "count": 22,
    "events": [
        {
            "event_id": "F06-29-20261203201001-98b1",
            "building_code": "F06",
            "building_door_id": "29",
            "user_identity": "rz0p",
            "access_time": "2026-12-03T20:10:01Z",
            "result": "granted"
        }
    ]
}
```

The events were returned in ascending chronological order. The count increased from 12 during C1 to 22 after C3 added 10 valid events.

### 2. After-hours access

```bash
curl -s "http://127.0.0.1:8000/buildings/J10/after-hours?date=2026-11-02"
```

Response:

```json
{
    "building_code": "J10",
    "date": "2026-11-02",
    "count": 2,
    "events": [
        {
            "event_id": "J10-11-20261102013000-c000",
            "building_code": "J10",
            "building_door_id": "11",
            "user_identity": "chk1a",
            "access_time": "2026-11-02T01:30:00Z",
            "result": "granted"
        },
        {
            "event_id": "J10-11-20261102231000-c009",
            "building_code": "J10",
            "building_door_id": "11",
            "user_identity": "chk1a",
            "access_time": "2026-11-02T23:10:00Z",
            "result": "granted"
        }
    ]
}
```

Both events were granted and occurred within the required after-hours period in UTC.

### 3. User access history

```bash
curl -s "http://127.0.0.1:8000/users/chk1a/access?limit=3"
```

Response:

```json
{
    "user_identity": "chk1a",
    "count": 3,
    "events": [
        {
            "event_id": "J10-11-20261102231000-c009",
            "building_code": "J10",
            "building_door_id": "11",
            "user_identity": "chk1a",
            "access_time": "2026-11-02T23:10:00Z",
            "result": "granted"
        },
        {
            "event_id": "A01-23-20261102180000-c027",
            "building_code": "A01",
            "building_door_id": "23",
            "user_identity": "chk1a",
            "access_time": "2026-11-02T18:00:00Z",
            "result": "granted"
        },
        {
            "event_id": "J10-11-20261102123000-c006",
            "building_code": "J10",
            "building_door_id": "11",
            "user_identity": "chk1a",
            "access_time": "2026-11-02T12:30:00Z",
            "result": "denied"
        }
    ]
}
```

The endpoint returned exactly three events, ordered newest first.

### 4. Individual event

```bash
curl -s "http://127.0.0.1:8000/events/J10-11-20261102231000-c009"
```

Response:

```json
{
    "event_id": "J10-11-20261102231000-c009",
    "building_code": "J10",
    "building_door_id": "11",
    "user_identity": "chk1a",
    "access_time": "2026-11-02T23:10:00Z",
    "result": "granted"
}
```

I also tested an unknown event:

```bash
curl -i "http://127.0.0.1:8000/events/nonexistent-event"
```

Response:

```text
HTTP/1.1 404 Not Found
```

```json
{
    "Code": "NotFoundError",
    "Message": "event nonexistent-event not found"
}
```

### 5. File processing logs

```bash
curl -s http://127.0.0.1:8000/files
```

Shortened response containing the mixed file used in C3:

```json
[
    {
        "file_key": "uploads/F06-25/20261203T212706-ba78.json",
        "processed_at": "2026-12-03T21:27:06+00:00",
        "status": "partial",
        "valid": 10,
        "rejected": 6,
        "reasons": [
            "R5 access_time in the future",
            "R4 bad user_identity",
            "R1 missing user_identity",
            "R6 result not granted/denied",
            "R3 door not 10-69",
            "R2 unknown building"
        ]
    }
]
```

The full response contained 15 file records, ordered by processing time from newest to oldest.

## Tests

To run the tests from the project4 directory:

```bash
cd access-events
python -m pytest -q
cd ..
```

The November 30 code pack includes 14 tests. All 14 tests passed.

### Test coverage

| Test or group | What it verifies |
|---|---|
| `test_good_file_then_building_route` | Successful ingestion of five events and chronological building access results. |
| `test_same_file_twice_and_duplicate_inside_file` | Duplicate events within one file, repeated uploads, and reader retries do not create duplicate events. |
| `test_user_route_newest_first` | User access results are returned newest first and respect the requested limit. |
| `test_event_route_and_404` | Individual event retrieval, UTC conversion across midnight, and HTTP 404 for unknown events. |
| `test_after_hours` | Only granted after-hours events are returned. |
| `test_broken_json_is_rejected_not_raised` | Invalid JSON is rejected without raising an exception. |
| `test_missing_date_is_400` | A missing date parameter returns HTTP 400. |
| `test_rules` — R1 | Missing required fields are rejected. |
| `test_rules` — R2 | Unknown building codes are rejected. |
| `test_rules` — R3 | Invalid door IDs are rejected. |
| `test_rules` — R4 | Invalid user identity formats are rejected. |
| `test_rules` — R5, future | Events more than five minutes in the future are rejected. |
| `test_rules` — R5, timezone | Timestamps without a timezone are rejected. |
| `test_rules` — R6 | Invalid access results are rejected. |

### Initial results

- Live pipeline checks: 15/15 passed.
- Pytest: 14 passed, 0 failed.
- Dead-letter queue: 0 events.

### Deliberate test failure

To demonstrate that the tests can detect incorrect validation behavior, I temporarily disabled rule R3 in `access-events/chalicelib/validate.py`.

Before making any changes, I ran the tests and received:

```text
14 passed in 1.11s
```

I then commented out lines 30 and 31, which are responsible for rejecting invalid door IDs:

```python
door = str(event["building_door_id"])
# if not door.isdigit() or not 10 <= int(door) <= 69:  # R3
#     return None, "R3 door not 10-69"
```

After disabling R3, I ran the tests again. The following test failed:

```text
tests/test_app.py::test_rules[change2-R3]
```

The test used an invalid door ID of `"7"` and expected the rejection reason to begin with `R3`.

The failing assertion was on line 105 of `tests/test_app.py`:

```python
assert reason.startswith(rule)
```

The recorded error message was:

```text
AttributeError: 'NoneType' object has no attribute 'startswith'
```

The test failed because disabling R3 allowed the invalid door ID to pass validation. Instead of returning an R3 rejection reason, the validation function returned `None`.

The results were:

```text
1 failed, 13 passed in 1.08s
```

I restored the original validation rule:

```python
door = str(event["building_door_id"])
if not door.isdigit() or not 10 <= int(door) <= 69:  # R3
    return None, "R3 door not 10-69"
```

After restoring the rule, I ran the tests again and received:

```text
14 passed in 1.01s
```

I also ran:

```bash
git diff -- access-events/chalicelib/validate.py
```

The command returned no output, confirming that the validation file was restored to its committed version.

| Testing stage | Passed | Failed | Time |
|---|---|---|---|
| Original validation code | 14 | 0 | 1.11s |
| R3 temporarily disabled | 13 | 1 | 1.08s |
| R3 restored | 14 | 0 | 1.01s |

This experiment demonstrated that the tests are capable of detecting missing validation logic rather than simply passing regardless of the implementation.

### Project checker evidence

![check_project.py output](docs/check-project.png)

The initial project checker confirmed that all 15 live checks and all 14 unit tests passed. The remaining issues at that stage were related to incomplete documentation and required screenshots.

## Reflection

Before this project, I did not fully understand how event-driven systems could process data without constantly checking for new information. I learned that uploading a file to S3 can automatically trigger a Lambda function and that DynamoDB key design determines how efficiently information can be retrieved. One of the most interesting parts was seeing that uploading the same file twice did not create duplicate records.

The chaos experiments also helped me understand why different errors require different responses. Seeing both failed files successfully recover from the dead-letter queue showed me the importance of designing systems that can recover from failures.

In Project 2, we used SQS and Prefect to coordinate processing, while Project 3 used Kafka to handle continuous streams. I would choose Lambda when independent files need to be processed as they arrive, Kafka for continuous high-volume streams, and Prefect for workflows involving multiple coordinated processing steps.

## Acknowledgements

The initial project kit and November 30 code pack were provided by the DS 3022 instructor.

I used ChatGPT to help understand the project requirements, develop my original key design and implementation, troubleshoot errors, understand the validation rules, calculate estimated costs, and draft and organize my README.

I checked the technical explanations and results by running the pipeline in my local environment, inspecting Lambda logs, querying the API, reviewing the provided source code, running the project checker, performing a deliberate test failure, and comparing the actual results of the chaos experiments with my predictions.

AWS pricing pages are referenced in design decision 6.