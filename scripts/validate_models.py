import app.models

from app.models.base import Base


def validate_models():
    metadata = Base.metadata

    print("\n========== MODEL VALIDATION ==========")

    tables = metadata.tables

    print(f"\nTotal registered tables: {len(tables)}")

    print("\nRegistered tables:")

    for table_name in sorted(tables):
        print(f"  - {table_name}")

    print("\n========== FOREIGN KEY VALIDATION ==========")

    total_foreign_keys = 0
    errors = []

    for table in tables.values():
        for foreign_key in table.foreign_keys:
            total_foreign_keys += 1

            try:
                target = foreign_key.column
                print(
                    f"{table.name}.{foreign_key.parent.name}"
                    f" -> {target.table.name}.{target.name}"
                )
            except Exception as error:
                errors.append(
                    f"{table.name}.{foreign_key.parent.name}: {error}"
                )

    print(f"\nTotal foreign keys: {total_foreign_keys}")

    print("\n========== CONSTRAINT VALIDATION ==========")

    for table in tables.values():
        for constraint in table.constraints:
            print(f"{table.name}: {constraint.name or type(constraint).__name__}")

    print("\n========== INDEX VALIDATION ==========")

    for table in tables.values():
        for index in table.indexes:
            print(f"{table.name}: {index.name}")

    if errors:
        print("\nVALIDATION FAILED:")

        for error in errors:
            print(error)

        raise SystemExit(1)

    print("\nAll registered foreign keys resolved successfully.")
    print("Model metadata validation completed.")


if __name__ == "__main__":
    validate_models()
