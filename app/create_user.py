"""Provision a password login from a trusted local terminal."""

import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Connections
from app.errors import ServiceError
from app.models import Role
from app.schemas import Coordinates, Credentials
from app.services.accounts import create_account


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=list(Role))
    parser.add_argument("username")
    parser.add_argument("--capacity", type=int)
    parser.add_argument("--lat", type=float)
    parser.add_argument("--lng", type=float)
    args = parser.parse_args()
    role = Role(args.role)
    if role == Role.rider:
        if args.capacity is None or not 1 <= args.capacity <= 2147483647:
            parser.error("Riders require a positive integer --capacity up to 2147483647")
    elif args.capacity is not None:
        parser.error("--capacity is only valid for riders")
    location = None
    if role == Role.restaurant:
        if (
            args.lat is None
            or args.lng is None
            or not (-85.05112878 <= args.lat <= 85.05112878 and -180 <= args.lng <= 180)
        ):
            parser.error("Restaurant pickup requires valid --lat and --lng")
        location = Coordinates(lat=args.lat, lng=args.lng)
    elif args.lat is not None or args.lng is not None:
        parser.error("Only restaurants use static pickup coordinates")
    try:
        credentials = Credentials(username=args.username, password=getpass("Password: "))
    except ValidationError as exc:
        parser.error(exc.errors()[0]["msg"])
    connections = Connections(Settings())
    try:
        with Session(connections.engine, expire_on_commit=False) as db:
            user = create_account(db, credentials, role, args.capacity, location)
            print(f"Created {user.role} {user.id}")
    except ServiceError as exc:
        parser.error(str(exc))
    finally:
        connections.close()


if __name__ == "__main__":
    main()
