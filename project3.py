import argparse
import os
import struct
import sys


BLOCK_SIZE = 512
MAGIC = b"4348PRJ3"
HEADER = struct.Struct(">8sQQ")


def create_index(filename):
    header = HEADER.pack(MAGIC, 0, 1)
    block = header.ljust(BLOCK_SIZE, b"\0")

    # Exclusive creation protects an existing file from being overwritten.
    with open(filename, "xb") as index_file:
        index_file.write(block)

    print(f"Created index file: {filename}")


def read_header(index_file):
    index_file.seek(0)
    block = index_file.read(BLOCK_SIZE)

    if len(block) != BLOCK_SIZE:
        raise ValueError("Invalid index file: incomplete header.")

    magic, root_id, next_block_id = HEADER.unpack_from(block)
    if magic != MAGIC:
        raise ValueError("Invalid index file: incorrect magic bytes.")

    file_size = os.fstat(index_file.fileno()).st_size
    if file_size % BLOCK_SIZE != 0:
        raise ValueError("Invalid index file: incomplete block.")

    if next_block_id != file_size // BLOCK_SIZE:
        raise ValueError("Invalid index file: incorrect next block ID.")

    if root_id >= next_block_id:
        raise ValueError("Invalid index file: root block is outside the file.")

    if root_id == 0 and next_block_id != 1:
        raise ValueError("Invalid index file: empty tree has node blocks.")

    return root_id, next_block_id


def main():
    parser = argparse.ArgumentParser(
        description="Create and manage a disk-based B-tree index."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    create_parser = commands.add_parser("create")
    create_parser.add_argument("filename")

    args = parser.parse_args()

    try:
        if args.command == "create":
            create_index(args.filename)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())