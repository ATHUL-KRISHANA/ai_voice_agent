from livekit import agents
from mykare_agent.src.voice_agent import server

if __name__ == "__main__":
    agents.cli.run_app(server)