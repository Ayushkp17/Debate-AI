
import asyncio
import asyncpg
import os
from dotenv import load_dotenv

async def test_db():
    load_dotenv()
    db_url = os.getenv("DATABASE_URL")
    print(f"Testing connection to: {db_url}")
    try:
        conn = await asyncpg.connect(db_url)
        print("Successfully connected to the database!")
        await conn.close()
    except Exception as e:
        print(f"Failed to connect to the database: {e}")

if __name__ == "__main__":
    asyncio.run(test_db())
