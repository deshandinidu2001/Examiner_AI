# Tutor tool flow

```mermaid
flowchart TD
    A["Check school scope and redact input"] --> B["Plan the next tool"]
    B -->|"Valid unused tool and fewer than four calls"| C["Validate tool inputs"]
    C --> D["Run a scoped service"]
    D --> B
    B -->|"Finish, repeated tool, or limit"| E["Stream results and citations"]
    A -->|"Refused"| E
```

Select **Tutor mode** on the Study tab or call `POST /agent/chat` with a bearer token. Ask which topic needs practice and request a question. The tutor can read progress, choose a weak topic, and offer an eligible question. Textbook calls stream the same verified citations as Study. A grading request requires the ID of a submitted session owned by the caller.

Planner state lives for the request. It carries the checked input, tool names already called, and the returned observations. Logs record tool names and step numbers. The scripted tests use fake tools and a fake model to check the weak-topic path, refusal, and loop termination.
