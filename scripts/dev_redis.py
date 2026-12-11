"""A local stand-in for Redis when Docker is not available: fakeredis speaking the Redis protocol.

Data lives in memory and is lost on exit, which is fine: PostgreSQL is the source of truth.
Development only. Run: uv run --directory backend python ../scripts/dev_redis.py
"""

from fakeredis import TcpFakeServer

if __name__ == "__main__":
    print("fakeredis listening on 127.0.0.1:6379 (Ctrl+C to stop)", flush=True)
    TcpFakeServer(("127.0.0.1", 6379)).serve_forever()
