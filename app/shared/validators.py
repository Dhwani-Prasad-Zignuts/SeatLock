from typing import Annotated

from pydantic import Field


# Primary keys are PostgreSQL INTEGER columns. A larger number makes
# the database driver raise an error instead of finding no row.
MAX_DB_ID = 2_147_483_647

DbId = Annotated[int, Field(ge=1, le=MAX_DB_ID)]
