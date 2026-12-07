import json
import sys


def main():
    request = json.load(sys.stdin)
    selected = [
        hit["id"]
        for hit in request["hits"]
        if not hit["archived"] and hit["score"] >= request["threshold"]
    ]
    print(json.dumps({"ids": selected}))


if __name__ == "__main__":
    main()
