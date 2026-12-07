import json
import re
import sys

TOPICS = {
    "thunderstorm": r"гроз|thunderstorm",
    "smoke": r"курени|сигарет|табачн|пожар|дым|smok|tobacco",
    "air": r"загрязнен|загрязнён|качеств\w+ воздух|\baqi\b|air pollution",
    "allergens": r"аллерген|животн|плесен|пылев\w+ клещ|allergen",
    "exercise": r"спорт|нагрузк|тренировк|физическ\w+ активност|exercis",
}


def main():
    question = json.load(sys.stdin)["question"].lower()
    topic = next((key for key, expression in TOPICS.items() if re.search(expression, question)), "general")
    print(json.dumps({"topic": topic}))


if __name__ == "__main__":
    main()
