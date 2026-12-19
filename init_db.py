import asyncio
import os

import asyncpg
from dotenv import load_dotenv

load_dotenv()

async def init_db():
    try:
        admin_url = os.getenv("POSTGRES_ADMIN_URL")
        if not admin_url:
            raise RuntimeError(
                "POSTGRES_ADMIN_URL is not configured. "
                "Set it in the repository-root .env."
            )

        conn = await asyncpg.connect(admin_url)
        print("Connected to postgres server successfully!")
        
        # Check if database AI_user exists
        database_name = os.getenv("POSTGRES_DATABASE", "AI_user")
        row = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            database_name,
        )
        if not row:
            print(f"Creating database {database_name}...")
            await conn.execute(
                'CREATE DATABASE "{}"'.format(database_name.replace('"', '""'))
            )
            print(f"Database {database_name} created successfully!")
        else:
            print(f"Database {database_name} already exists.")
            
        await conn.close()
        return True
    except Exception as e:
        print(f"PostgreSQL connection error: {e}")
        return False

if __name__ == "__main__":
    success = asyncio.run(init_db())
