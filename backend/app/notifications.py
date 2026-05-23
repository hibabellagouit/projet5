"""Notifications simulées (logs console)."""


def notify(event: str, recipient: str, subject: str, body: str) -> None:
    print(
        f"[NOTIFICATION] event={event} to={recipient} subject={subject} | {body}",
        flush=True,
    )
