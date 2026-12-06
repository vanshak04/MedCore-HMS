import asyncio

from app.core.database import appointments_collection


STATUS_MIGRATIONS = {
    "scheduled": "PENDING",
    "confirmed": "CONFIRMED",
    "in_progress": "IN_PROGRESS",
    "completed": "COMPLETED",
    "cancelled": "CANCELLED",
    "no_show": "NO_SHOW",
}


async def migrate_appointment_statuses():
    total_updated = 0

    for old_status, new_status in STATUS_MIGRATIONS.items():
        result = await appointments_collection.update_many(
            {"status": old_status},
            {"$set": {"status": new_status}}
        )

        total_updated += result.modified_count

        print(
            f"{old_status} -> {new_status}: "
            f"{result.modified_count} document(s) updated"
        )

    print(f"Migration complete. Total documents updated: {total_updated}")


if __name__ == "__main__":
    asyncio.run(migrate_appointment_statuses())

