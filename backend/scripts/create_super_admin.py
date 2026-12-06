import asyncio
from datetime import datetime, timezone
from getpass import getpass

from app.core.database import users_collection, db, client


async def create_super_admin():
    email = input("Enter the verified account email: ").strip().lower()

    confirmation = input(
        f"Promote {email} to Super Admin? (yes/no): "
    ).strip().lower()

    if confirmation != "yes":
        print("Operation cancelled.")
        return

    now = datetime.now(timezone.utc)
    settings_collection = db["system_settings"]

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                existing_admin = await users_collection.find_one(
                    {"role": "super_admin"},
                    session=session
                )

                if existing_admin:
                    raise ValueError("A Super Admin already exists.")

                user = await users_collection.find_one(
                    {
                        "email": email,
                        "account_status": "active",
                        "email_verified_at": {"$ne": None}
                    },
                    session=session
                )

                if user is None:
                    raise ValueError(
                        "No active, email-verified account found."
                    )

                await settings_collection.insert_one(
                    {
                        "_id": "super_admin_bootstrap",
                        "user_id": user["_id"],
                        "created_at": now
                    },
                    session=session
                )

                await users_collection.update_one(
                    {"_id": user["_id"]},
                    {
                        "$set": {
                            "role": "super_admin",
                            "updated_at": now
                        }
                    },
                    session=session
                )

        print("Super Admin provisioned successfully.")

    except ValueError as error:
        print(error)

    except Exception as error:
        print(f"Provisioning failed: {error}")

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(create_super_admin())