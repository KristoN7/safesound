#!/bin/bash

while true; do
    # 1. ZAWSZE upewniaj się, że portal (Panel Admina) działa
    if ! pgrep -f "wifi_portal.py" > /dev/null; then
        echo "SafeSound: Flask nie działa. Uruchamiam proces w tle..."
        sudo /home/krzysztof/safesound/venv/bin/python3 /home/krzysztof/safesound/wifi_portal.py &
    fi

    # 2. Sprawdź ping (tylko 1 pakiet, czekaj max 2 sekundy)
    if ! ping -c 1 -W 2 8.8.8.8 >/dev/null 2>&1; then
        echo "SafeSound: Brak internetu. Hotspot powinien działać."
    else
        # 3. Jeśli internet JEST, wyłącz hotspot ratunkowy (żeby nie zakłócał domowego WiFi)
        # Zauważ, że usunęliśmy stąd komendę 'pkill'!
        sudo nmcli con down SafeSound-Config >/dev/null 2>&1
    fi

    # Czekaj 60 sekund przed kolejnym sprawdzeniem
    sleep 60
done
