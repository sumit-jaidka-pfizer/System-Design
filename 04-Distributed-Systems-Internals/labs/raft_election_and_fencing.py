from dataclasses import dataclass

from rich.console import Console
from rich.table import Table


def collect_votes(ballots: dict[str, str], candidate: str, reachable: str) -> int:
    for voter in reachable:
        ballots.setdefault(voter, candidate)
    return sum(choice == candidate for choice in ballots.values())


@dataclass
class FencedRegister:
    quantity: int = 1
    highest_token: int = 0

    def write(self, token: int, quantity: int) -> bool:
        if token < self.highest_token:
            return False
        self.highest_token = token
        self.quantity = quantity
        return True


def main() -> None:
    majority = len("ABCDE") // 2 + 1
    ballots: dict[str, str] = {}
    elections = Table(title=f"One term, five replicas: {majority} votes needed")
    elections.add_column("Candidate")
    elections.add_column("Requested votes from")
    elections.add_column("Votes held", justify="right")
    elections.add_column("Has majority?")
    for candidate, reachable, expected in (("D", "DE", 2), ("A", "ABC", 3), ("B", "ABC", 0)):
        votes = collect_votes(ballots, candidate, reachable)
        if votes != expected:
            raise RuntimeError(f"Unexpected vote count for {candidate}")
        elections.add_row(candidate, ", ".join(reachable), str(votes), "Yes" if votes >= majority else "No")

    register = FencedRegister()
    writes = Table(title="Separate experiment: the order register checks fencing tokens")
    writes.add_column("Attempt")
    writes.add_column("Token", justify="right")
    writes.add_column("Tried quantity", justify="right")
    writes.add_column("Accepted?")
    writes.add_column("Saved quantity", justify="right")
    for label, token, quantity, expected in (
        ("Worker A before pause", 7, 2, (True, 2)),
        ("Worker B takes over", 8, 3, (True, 3)),
        ("Worker A resumes", 7, 9, (False, 3)),
        ("Worker B writes again", 8, 4, (True, 4)),
    ):
        accepted = register.write(token, quantity)
        if (accepted, register.quantity) != expected:
            raise RuntimeError(f"Unexpected register state for {label}")
        writes.add_row(label, str(token), str(quantity), "Yes" if accepted else "No", str(register.quantity))

    console = Console()
    console.print(elections)
    console.print(writes)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Intersecting votes constrain elections. "
        "Separately, a resource must check the token to reject a stale writer. Both cases are models."
    )


if __name__ == "__main__":
    main()