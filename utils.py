import datetime
import json
import re

from config import BLOCKLIST

import requests

# tickers = requests.get("https://api.binance.com/api/v1/exchangeInfo").json()
# symbols = [x["symbol"] for x in tickers['symbols']]
# symbols = sorted(symbols, key=lambda i: len(i), reverse=True)

symbols = []
with open("symbols.json", "r") as f:
    symbols = json.loads(f.read())


def stoploss_generator(entries, possition):
    entry = float(entries[0])
    stoploss = entry - (0.1 * entry)
    if possition == "Short":
        stoploss = entry + (0.1 * entry)
    return round(stoploss, 8)


def validate_entries(datas):
    entries = list(map(float, datas["entries"].copy()))
    if len(entries) == 1:
        return entries
    if datas["type"] == "Short":
        entries = sorted(entries, reverse=True)
        diff = (abs(entries[0] - entries[1])/max(entries))*100
        if diff > 20:
            del entries[entries.index(max(entries))]
    else:
        entries = sorted(entries)
        diff = (abs(entries[0] - entries[1])/min(entries))*100
        if diff > 20:
            del entries[entries.index(min(entries))]
    return entries


def parse_signal(text):
    results = {
        "symbol": None,
        "leverage": None,
        "positionsize": None,
        "trendline": None,
        "type": None,
        "stoploss": None,
        "entries": None,
        "targets": []
    }
    filtered_signal = text.replace('/','').replace("\n\n", "\n").upper()
    first_3_lines = filtered_signal.split('\n')[:5]
    string_to_parse = ' '.join(first_3_lines)
    for i in BLOCKLIST:
        string_to_parse = string_to_parse.replace(i, "")
    for s in string_to_parse.split(" "):
        for symbol in symbols["all"]:
            if symbol in s:
                results["symbol"] = symbol
                break
    if not results["symbol"]:
        for s in string_to_parse.split(" "):
            for symbol in symbols["exceptions"]:
                if symbol in s:
                    results["symbol"] = symbol + "USDT"
                    break
    lines = [line for line in text.split("\n") if len(line) != 0]
    for line in lines:
        if re.match(r".*leverage.*?\:?.*?[x|X]?([0-9]{1,})[x|X]?\s*.?\-?\s*[x|X]?([0-9]{1,})?[x|X]?", line, re.M|re.I):
            groups = re.match(r".*leverage.*?\:?.*?[x|X]?([0-9]{1,})[x|X]?\s*.?\-?\s*[x|X]?([0-9]{1,})?[x|X]?", line, re.M|re.I).groups()
            results["leverage"] = f"{groups[0]}x"
            if not groups[1] is None:
                results["leverage"] = f"{groups[0]}x - {groups[1]}x"
            continue
        if re.match(r".*(short|long|spot).*", line, re.M|re.I):
            _type = re.match(r".*(short|long|spot).*", line, re.M|re.I).group(1)
            if _type == "spot":
                _type = "long"
            results["type"] = _type.title()
            continue
    text = re.sub(r"binance\s*\:?\s*([0-9]+\.?[0-9]*).*", "", text, 1, re.M|re.I)
    if not results["leverage"]:
        if re.search(r"(x\d+|\d+x)", text, re.M|re.I):
            results["leverage"] = re.search(r"(x\d+|\d+x)", text, re.M|re.I).group(1).lower().replace("x", "") + "x"
    text = text.replace("🔛", "-")
    if re.search(r".*(psl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I):
        results["positionsize"] = re.search(r".*(psl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I).group(2)
        text = re.sub(r".*(psl)\:?.*?\n?([0-9]+\.?[0-9]*)", "", text, 1, re.M|re.I)
    if re.findall(r".*(trend|tsl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I):
        results["trendline"] = []
        for item in re.finditer(r".*(trend|tsl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I):
            results["trendline"].append(float(item.group(2)))
            text = item.re.sub("", text, 1)
        results["trendline"] = list(map(str, sorted(results["trendline"])))
    if re.search(r".*(stop|sl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I):
        stoploss = re.search(r".*(stop|sl)\:?.*?\n?([0-9]+\.?[0-9]*)", text, re.M|re.I).group(2)
        if len(stoploss) < 2:
            results["stoploss"] = f"{stoploss}%"
        else:
            results["stoploss"] = float(stoploss)
        text = re.sub(r".*(stop|sl)\:?.*?\n?([0-9]+\.?[0-9]*)", "", text, 1, re.M|re.I)
    if re.findall(r"entry\s*\d+\:?\s*([0-9]+\.?[0-9]*)", text, re.M|re.I):
        entries = re.findall(r"entry\s*\d+\:?\s*([0-9]+\.?[0-9]*)", text, re.M|re.I)
        entries.insert(0, 0)
        text = re.sub(r"entry\s*\d+\:?\s*([0-9]+\.?[0-9]*)", "", text, 1, re.M|re.I)
    elif re.search(r".*(entry|enter).*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)\s*[-|_]?.*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)?.*?\-?.*?\s*([0-9]+\.?[0-9]*)?.*?", text, re.M|re.I):
        entries = list(re.search(r".*(entry|enter).*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)\s*[-|_]?.*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)?.*?\-?.*?\s*([0-9]+\.?[0-9]*)?.*?", text, re.M|re.I).groups())
        text = re.sub(r".*(entry|enter).*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)\s*[-|_]?.*?\n*([0-9]{1,})?\)?\s*([0-9]+\.?[0-9]*)?.*?\-?.*?\s*([0-9]+\.?[0-9]*)?.*?", "", text, 1, re.M|re.I)
    else:
        entries = list(re.search(r".*?\s*([0-9]+\.?[0-9]*).*?", text, re.M|re.I).groups())
        text = re.sub(r".*?\s*([0-9]+\.?[0-9]*).*?", "", text, 1, re.M|re.I)
    entries = [ent for ent in entries if not ent is None]
    if len(entries) > 1:
        entries = entries[1:]
        for i in entries:
            if len(i) == 1 and i not in ["1", "2"]:
                entries[entries.index(i)-1] = entries[entries.index(i)-1] + i
    results["entries"] = list(map(str, list(map(float, [ent for ent in entries if len(ent) > 1]))))
    results["entries"] = list(map(str, validate_entries(results)))
    text = re.sub(r".*leverage.*?\:?.*?[x|X]?([0-9]{1,})[x|X]?\s*.?\-?\s*[x|X]?([0-9]{1,})?[x|X]?", "", text, 1, re.M|re.I)
    text = re.sub(r".*(short|long).*", "", text, 1, re.M|re.I)
    text = text.strip()
    results["targets"] = re.findall(r"([0-9]+\.[0-9]+)(?!\%)", text, re.M|re.I)
    if not results["stoploss"]:
        results["stoploss"] = stoploss_generator(results["entries"], results["type"])
    if not results["type"]:
        if float(results["targets"][0]) < float(results["targets"][-1]):
            results["type"] = "Long"
        else:
            results["type"] = "Short"
    results["targets"] = sorted(results["targets"], key=lambda i: float(i))
    if results["type"] == "Short":
        results["targets"] = results["targets"][::-1]
    return results


def target_generator(datas, index):
    targets = datas["targets"].copy()
    while len(targets) - 1 != index:
        last_target = float(targets[-1])
        if datas["type"] == "Short":
            new_target = last_target - (0.08 * last_target)
        else:
            new_target = last_target + (0.08 * last_target)
        targets.append(str(round(new_target, 5)))
    return round(float(targets[index]), 5)


def entry_generator(datas, index):
    diff = 0.0001
    entries = datas["entries"].copy()
    _type = datas["type"]
    stoploss = datas["stoploss"]
    if isinstance(stoploss, str):
        stoploss = float(stoploss.replace("%", "")) / 100
        if _type == "Long":
            stoploss = float(entries[0]) - (stoploss * float(entries[0]))
        else:
            stoploss = float(entries[0]) + (stoploss * float(entries[0]))
    time_to_repeat = 0
    if _type is None:
        return 0
    while len(entries) - 1 != index:
        if time_to_repeat > 20:
            return 0
        time_to_repeat += 1
        last_entry = float(entries[-1])
        if _type == "Short":
            new_entry = last_entry + (diff * last_entry)
            if new_entry >= stoploss:
                diff /= 2
                continue
        else:
            new_entry = last_entry - (diff * last_entry)
            if new_entry <= stoploss:
                diff /= 2
                continue
        entries.append(str(round(new_entry, 8)))
    return float(entries[index])


def get_price(symbol):
    price = None
    if not symbol:
        return price
    if symbol.endswith("USDT"):
        symbol = symbol[:-4]
    elif symbol.endswith("ETH"):
        symbol = symbol[:-3]
    try:
        res = requests.get("https://price.alphacyber.me/{}".format(symbol)).json()
        if res["ok"]:
            price = res["result"]
    except:
        pass
    return price


def display_signal(text, datas):
    try:
        detected_configs = re.findall(r"(\[.*\])", text, re.M)
        configs = {}
        for i in detected_configs:
            text = text.replace(i, "")
            groups = re.search(r"\[(.*)[=](.*)\]", i, re.M).groups()
            configs[groups[0]] = groups[1]
        text = text.strip()
        target_indexes = re.findall(r"\{TARGET(\d+)\}", text, re.M)
        target_status = "all"
        if len(target_indexes) > 1:
            target_indexes = [int(i)-1 for i in target_indexes]
            target_status = "index"
        entry_indexes = re.findall(r"\{ENTRY(\d+)\}", text, re.M)
        entry_status = "all"
        if len(entry_indexes) > 1:
            entry_indexes = [int(i)-1 for i in list(set(entry_indexes))]
            entry_status = "index"
        LEVERAGE = "DELETED_LEVERAGE"
        if datas["leverage"]:
            LEVERAGE = datas["leverage"]
            if configs.get("LEVERAGE_PREFIX"):
                LEVERAGE = configs["LEVERAGE_PREFIX"] + " " + LEVERAGE
        POSITION_SIZE = "DELETED_POSITION_SIZE"
        if datas["positionsize"]:
            POSITION_SIZE = datas["positionsize"]
            if configs.get("POSITION_SIZE_PREFIX"):
                POSITION_SIZE = configs["POSITION_SIZE_PREFIX"] + " " + POSITION_SIZE
        TRENDLINES = "DELETED_TRENDLINE"
        if datas["trendline"]:
            TRENDLINES = datas["trendline"]
            TRENDLINE_SEPERATOR = " - "
            if configs.get("TRENDLINE_SEPERATOR"):
                TRENDLINE_SEPERATOR = configs["TRENDLINE_SEPERATOR"]
            if configs.get("TRENDLINE_PREFIX"):
                prefix = configs["TRENDLINE_PREFIX"]
                TRENDLINES = ["{} {}".format(prefix.replace("NUMBERED", str(TRENDLINES.index(tr)+1)), tr) for tr in TRENDLINES]
            TRENDLINES = TRENDLINE_SEPERATOR.join(TRENDLINES)
        ENTRIES_SEPERATOR = " - "
        if configs.get("ENTRIES_SEPERATOR"):
            ENTRIES_SEPERATOR = configs["ENTRIES_SEPERATOR"]
        ENTRIES = datas["entries"]
        if configs.get("ENTRIES_PREFIX"):
            prefix = configs["ENTRIES_PREFIX"]
            ENTRIES = ["{} {}".format(prefix.replace("NUMBERED", str(ENTRIES.index(ent)+1)), "{:.8f}".format(round(ent, 8)) if round(ent, 8) < 1 else "{:.2f}".format(round(ent, 8))) for ent in ENTRIES]
        TARGETS = datas["targets"]
        TARGETS_COUNT = len(TARGETS)
        if configs.get("TARGETS_COUNT"):
            try:
                TARGETS_COUNT = int(configs["TARGETS_COUNT"])
            except:
                pass
        TARGETS_SEPERATOR = "\n"
        if configs.get("TARGETS_SEPERATOR"):
            TARGETS_SEPERATOR = configs["TARGETS_SEPERATOR"].replace(r'\n', '\n')
        if "{PRICE}" in text:
            price = get_price(datas["symbol"])
            if not price:
                return None
            if price < 0.0001:
                price *= 1000
            if price < 1:
                price = "{:.8f}".format(price)
            else:
                price = "{:.2f}".format(price)
            text = text.replace("{PRICE}", price)
        if "{ID}" in text:
            text = text.replace("{ID}", "#{TYPE}_{SYMBOL}_{DATE}_WithDCA".format(TYPE=datas["type"], SYMBOL=datas["symbol"], DATE=datetime.datetime.now().strftime("%d_%m_%Y_%H_%M")))
        if "{LEVERAGE}" in text:
            text = text.replace("{LEVERAGE}", LEVERAGE)
        if "{POSITION_SIZE}" in text:
            text = text.replace("{POSITION_SIZE}", POSITION_SIZE)
        if "{TRENDLINE}" in text:
            text = text.replace("{TRENDLINE}", TRENDLINES)
        if entry_status == "all":
            ENTRIES = ENTRIES_SEPERATOR.join(ENTRIES)
            text = text.replace("{ENTRIES}", ENTRIES)
        elif entry_status == "index":
            keys = {}
            prefix = ""
            if configs.get("ENTRIES_PREFIX"):
                prefix = configs["ENTRIES_PREFIX"]
            for index in entry_indexes:
                key = "{" + f"ENTRY{index+1}" + "}"
                try:
                    keys[key] = "{} {}".format(prefix.replace("NUMBERED", str(index+1)), "{:.8f}".format(float(ENTRIES[index])) if float(float(ENTRIES[index])) < 1 else "{:.2f}".format(float(ENTRIES[index]))).strip()
                except IndexError:
                    entry = entry_generator(datas, index)
                    keys[key] = "{} {}".format(prefix.replace("NUMBERED", str(index+1)), "{:.8f}".format(entry) if float(entry) < 1 else "{:.2f}".format(entry)).strip()
            for key, value in keys.items():
                text = text.replace(key, value)
        stoploss = datas["stoploss"]
        if isinstance(stoploss, float):
            stoploss = "{:.8f}".format(stoploss) if float(stoploss) < 1 else "{:.2f}".format(stoploss)
        if target_status == "all":
            if configs.get("TARGETS_PREFIX"):
                prefix = configs["TARGETS_PREFIX"]
                TARGETS = ["{} {}".format(prefix.replace("NUMBERED", str(TARGETS.index(target)+1)), "{:.8f}".format(round(float(target), 5)) if float(target) < 1 else "{:.2f}".format(round(float(target), 5))) for target in TARGETS]
            TARGETS = TARGETS[:TARGETS_COUNT]
            TARGETS = TARGETS_SEPERATOR.join(TARGETS)
            text = text.format(SYMBOL=datas["symbol"], TYPE=datas["type"], TARGETS=TARGETS, STOPLOSS=stoploss)
        elif target_status == "index":
            keys = {}
            prefix = ""
            if configs.get("TARGETS_PREFIX"):
                prefix = configs["TARGETS_PREFIX"]
            for index in target_indexes:
                key = "{" + f"TARGET{index+1}" + "}"
                try:
                    keys[key] = "{} {}".format(prefix.replace("NUMBERED", str(index+1)), "{:.8f}".format(round(float(TARGETS[index]), 5)) if float(TARGETS[index]) < 1 else "{:.2f}".format(round(float(TARGETS[index]), 5))).strip()
                except IndexError:
                    target = target_generator(datas, index)
                    keys[key] = "{} {}".format(prefix.replace("NUMBERED", str(index+1)), "{:.8f}".format(target) if target < 1 else "{:.2f}".format(target)).strip()
            for key, value in keys.items():
                text = text.replace(key, value)
            text = text.format(SYMBOL=datas["symbol"], TYPE=datas["type"], STOPLOSS=stoploss)
        lines = text.split("\n")
        for line in lines:
            for deleted_item in ["DELETED_LEVERAGE", "DELETED_POSITION_SIZE", "DELETED_TRENDLINE"]:
                if line.count(deleted_item) > 0:
                    text = text.replace(line + "\n", "")
        return text
    except IndexError:
        return None


def parse_notification(text):
    try:
        result = {
            "period": None,
            "profit": None,
            "target": None
        }
        period_dict = re.search(r"(period)\s*\:?\s*(?P<days>\d+\s*days)?\s*(?P<hours>\d+\s*hours)?\s*(?P<minutes>\d+\s*minutes)?\s*(?P<seconds>\d+\s*seconds)?", text, re.M|re.I).groupdict()
        keys_to_delete = []
        for key, value in period_dict.items():
            if value is None:
                keys_to_delete.append(key)
        for key in keys_to_delete:
            del period_dict[key]
        for key, value in period_dict.items():
            period_dict[key] = int(re.search(r"(\d+)", value, re.M|re.I).group(1))
        result["period"] = period_dict
        target_num = re.search(r"(target)\s*(s|\d+)", text, re.M|re.I).group(2).lower()
        if target_num == "s":
            result["target"] = "all"
        else:
            result["target"] = int(target_num)
        text = re.sub(r"take-profit", "", text, re.M|re.I)
        result["profit"] = float(re.search(r"(profit)\s*\:\s*([0-9]+\.?[0-9]*)%", text, re.M|re.I).group(2))
        return result
    except AttributeError:
        return None


def display_notification(text, notif_datas, signal_datas):
    if notif_datas["target"] == "all":
        notif_datas["target"] = len(signal_datas["targets"])
    if "{TARGET}" in text:
        text = text.replace("{TARGET}", str(notif_datas["target"]))
    if "{SYMBOL}" in text:
        text = text.replace("{SYMBOL}", signal_datas["symbol"])
    if "{PROFIT}" in text:
        text = text.replace("{PROFIT}", str(notif_datas["profit"]))
    if "{TYPE}" in text:
        text = text.replace("{TYPE}", signal_datas["type"])
    if "{PERIOD}" in text:
        period = ""
        for key, value in notif_datas["period"].items():
            period += f" {value} {key.title()}"
        text = text.replace("{PERIOD}", period.strip())
    if "{ID}" in text:
        text = text.replace("{ID}", "#{TYPE}_{SYMBOL}_{DATE}_WithDCA".format(TYPE=signal_datas["type"], SYMBOL=signal_datas["symbol"], DATE=datetime.datetime.now().strftime("%d_%m_%Y_%H_%M")))
    if "{STOPLOSS}" in text:
        text = text.replace("{STOPLOSS}", signal_datas["targets"][0])
    return text
