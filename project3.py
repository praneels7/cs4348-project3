import argparse
import os
import struct
import sys


BLOCK_SIZE = 512
MAGIC = b"4348PRJ3"
HEADER = struct.Struct(">8sQQ")

MIN_DEGREE = 10
MAX_KEYS = 2 * MIN_DEGREE - 1
MAX_CHILDREN = 2 * MIN_DEGREE
NODE = struct.Struct(">61Q")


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

class Node:
    def __init__(self, block_id, parent_id=0):
        self.block_id = block_id
        self.parent_id = parent_id
        self.keys = []
        self.values = []
        self.children = [0] * MAX_CHILDREN

    @property
    def is_leaf(self):
        return all(child_id == 0 for child_id in self.children)


def write_header(index_file, root_id, next_block_id):
    block = HEADER.pack(MAGIC, root_id, next_block_id)
    index_file.seek(0)
    index_file.write(block.ljust(BLOCK_SIZE, b"\0"))


def write_node(index_file, node):
    if node.block_id < 1:
        raise ValueError("A node must have a positive block ID.")

    if len(node.keys) != len(node.values):
        raise ValueError("Each key must have a corresponding value.")

    if len(node.keys) > MAX_KEYS:
        raise ValueError("A node cannot contain more than 19 keys.")

    if len(node.children) != MAX_CHILDREN:
        raise ValueError("A node must have exactly 20 child pointers.")

    padded_keys = node.keys + [0] * (MAX_KEYS - len(node.keys))
    padded_values = node.values + [0] * (MAX_KEYS - len(node.values))

    block = NODE.pack(
        node.block_id,
        node.parent_id,
        len(node.keys),
        *padded_keys,
        *padded_values,
        *node.children,
    )

    index_file.seek(node.block_id * BLOCK_SIZE)
    index_file.write(block.ljust(BLOCK_SIZE, b"\0"))


def read_node(index_file, block_id):
    file_size = os.fstat(index_file.fileno()).st_size
    if block_id < 1 or block_id * BLOCK_SIZE >= file_size:
        raise ValueError("Invalid node block ID.")

    index_file.seek(block_id * BLOCK_SIZE)
    block = index_file.read(BLOCK_SIZE)
    if len(block) != BLOCK_SIZE:
        raise ValueError("Invalid index file: incomplete node.")

    fields = NODE.unpack_from(block)
    stored_id, parent_id, key_count = fields[:3]

    if stored_id != block_id:
        raise ValueError("Invalid index file: node block ID mismatch.")

    if key_count > MAX_KEYS:
        raise ValueError("Invalid index file: too many keys in node.")

    node = Node(stored_id, parent_id)
    node.keys = list(fields[3:3 + key_count])
    node.values = list(fields[22:22 + key_count])
    node.children = list(fields[41:61])
    return node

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