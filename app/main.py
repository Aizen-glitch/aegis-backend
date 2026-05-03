from app.chat import chat
from rich.console import Console
from rich.markdown import Markdown

console = Console()

def main():
    agent_name = input("Name your agent: ").strip() or "Aegis"
    user_name = input("Your name: ").strip() or "User"

    console.print(f"\n[bold cyan]{agent_name}:[/bold cyan] Hello, {user_name}. I am {agent_name}. How can I assist you?\n")

    while True:
        user_input = input(f"[{user_name}]: ").strip()

        if not user_input:
            continue
        if user_input.lower() in ["exit", "quit", "bye"]:
            console.print(f"\n[bold cyan]{agent_name}:[/bold cyan] Goodbye, {user_name}.\n")
            break

        reply = chat(user_input, agent_name)
        console.print(f"\n[bold cyan]{agent_name}:[/bold cyan]")
        console.print(Markdown(reply))
        print()

if __name__ == "__main__":
    main()