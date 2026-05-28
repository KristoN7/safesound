import subprocess
import time
import os
import threading
from flask import Flask, request, render_template, redirect, url_for, send_from_directory
import os
import glob

app = Flask(__name__)

RECORDINGS_DIR = "/home/krzysztof/safesound/recordings"

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>SafeSound Setup</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: sans-serif; text-align: center; padding: 20px; }
        input { margin: 10px; padding: 10px; width: 80%; max-width: 300px; }
        input[type="submit"] { background: #007bff; color: white; border: none; cursor: pointer; }
    </style>
</head>
<body>
    <h1>SafeSound Wi-Fi Setup</h1>
    <p>Wprowadź dane swojej sieci:</p>
    <form action="/connect" method="post">
        <input type="text" name="ssid" placeholder="Nazwa sieci (SSID)" required><br>
        <input type="password" name="password" placeholder="Hasło" required><br>
        <input type="submit" value="Połącz i uruchom SafeSound">
    </form>
</body>
</html>
"""

@app.route('/')
def index():
    return HTML

@app.route('/connect', methods=['POST'])
def connect():
    ssid = request.form['ssid']
    pw = request.form['password']
    
    print(f"SafeSound: Otrzymano dane dla sieci {ssid}. Rozpoczynam procedurę przełączania...")

    def delayed_connect(ssid, pw):
        # 1. Dajmy 2 sekundy, aby Flask zdążył wysłać stronę "Łączenie..." do telefonu
        time.sleep(2)
        
        # 2. Brutalne wyłączenie hotspotu
        print("SafeSound: Zamykanie hotspotu...")
        subprocess.run("sudo nmcli con down SafeSound-Config", shell=True)
        subprocess.run("sudo nmcli con delete SafeSound-Config", shell=True)
        subprocess.run(f"sudo nmcli con delete '{ssid}'", shell=True)
        time.sleep(2)
        
        # 3. Próba połączenia z nową siecią
        cmd = f"sudo nmcli dev wifi connect '{ssid}' password '{pw}' name '{ssid}'"
        print(f"SafeSound: wykonuje: {cmd}")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

        if "successfully activated" in result.stdout:
            print(f"SafeSound: Sukces! Połączono z {ssid}.")
            # 4. Jeśli sukces, kończymy proces portalu, by systemd mógł ruszyć dalej
        else:
            print(f"SafeSound: Blad polaczenia: {result.stderr}")
            # 5. Jeśli błąd, przywracamy hotspot, żeby użytkownik mógł spróbować ponownie
            print("SafeSound: Przywracanie hotspotu ratunkowego...")
            start_hotspot()

    # Uruchamiamy procedurę w tle
    thread = threading.Thread(target=delayed_connect, args=(ssid, pw))
    thread.start()

    return """
    <h1>Trwa próba połączenia...</h1>
    <p>Hotspot zostanie teraz wyłączony. Jeśli dane są poprawne, Raspberry Pi połączy się z Twoją siecią.</p>
    <p>Jeśli po 30 sekundach nadal widzisz sieć 'SafeSound-Config', oznacza to, że hasło było błędne.</p>
    """

def get_cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            temp = int(f.read()) / 1000.0
        return f"{round(temp, 1)} °C"
    except Exception:
        return "Brak danych"

@app.route('/admin')
def admin_panel():
    # Upewniamy się, że folder istnieje, by skrypt się nie wywalił
    if not os.path.exists(RECORDINGS_DIR):
        os.makedirs(RECORDINGS_DIR)
        
    # 1. Pobieramy listę wszystkich plików .wav z folderu
    sciezki_plikow = glob.glob(os.path.join(RECORDINGS_DIR, "*.wav"))
    
    # Sortujemy pliki od najnowszych do najstarszych
    sciezki_plikow.sort(key=os.path.getmtime, reverse=True)
    
    # Wyciągamy same nazwy plików z pełnych ścieżek
    lista_plikow = [os.path.basename(p) for p in sciezki_plikow]
    ilosc_nagran = len(lista_plikow)
    
    # 2. Obliczamy całkowity rozmiar zajmowanego miejsca
    calkowity_rozmiar_bajtów = 0
    for p in sciezki_plikow:
        if os.path.isfile(p):
            calkowity_rozmiar_bajtów += os.path.getsize(p)
            
    # Formatujemy rozmiar do czytelnej formy (KB lub MB)
    rozmiar_mb = calkowity_rozmiar_bajtów / (1024 * 1024)
    if rozmiar_mb >= 0.1:
        rozmiar_str = f"{round(rozmiar_mb, 2)} MB"
    else:
        rozmiar_str = f"{round(calkowity_rozmiar_bajtów / 1024, 1)} KB"
	
    
    cpu_temp = get_cpu_temp()

    # Rendering szablonu HTML z przekazaniem danych dynamicznych
    return render_template('admin.html', 
                           ilosc_nagran=ilosc_nagran, 
                           rozmiar_folderu=rozmiar_str, 
                           lista_plikow=lista_plikow,
                           cpu_temp=cpu_temp)

@app.route('/admin/clear', methods=['POST'])
def clear_recordings():
    # Realizacja komunikacji zwrotnej: żądanie HTTP czyści zasoby systemowe
    sciezki_plikow = glob.glob(os.path.join(RECORDINGS_DIR, "*.wav"))
    usuniete = 0
    
    for p in sciezki_plikow:
        try:
            os.remove(p)
            usuniete += 1
        except Exception as e:
            print(f"Błąd usuwania pliku {p}: {e}")
            
    print(f"SafeSound System: Pomyślnie wyczyszczono folder. Usunięto plików: {usuniete}")
    
    # Po wyczyszczeniu wracamy na stronę główną panelu
    return redirect(url_for('admin_panel'))

@app.route('/audio/<filename>')
def serve_audio(filename):
    # Ta funkcja pozwala przeglądarce pobrać/odtworzyć plik .wav prosto z dysku
    # Bezpieczne przesyłanie plików z folderu RECORDINGS_DIR
    return send_from_directory(RECORDINGS_DIR, filename)

@app.route('/admin/delete/<filename>', methods=['POST'])
def delete_single_recording(filename):
    # Zabezpieczenie: os.path.basename zapobiega atakom typu Path Traversal
    safe_filename = os.path.basename(filename)
    file_path = os.path.join(RECORDINGS_DIR, safe_filename)
    
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
            print(f"SafeSound: Usunięto pojedynczy plik: {safe_filename}")
        except Exception as e:
            print(f"SafeSound: Błąd usuwania {safe_filename}: {e}")
            
    # Po usunięciu odświeżamy stronę
    return redirect(url_for('admin_panel'))

def start_hotspot():
    print("SafeSound: Przygotowywanie Hotspotu...")
    # Usuwamy stare śmieci, żeby nie było konfliktów
    subprocess.run("sudo nmcli con delete SafeSound-Config", shell=True, capture_output=True)
    subprocess.run("sudo nmcli con delete Hotspot", shell=True, capture_output=True)
    
    # Tworzymy hotspot (bez hasła dla łatwiejszego dostępu w trybie awaryjnym lub z hasłem safesound123)
    cmd = (
        "sudo nmcli dev wifi hotspot ifname wlan0 "
	"con-name SafeSound-Config "
        "ssid SafeSound-Config "
        "password 'safesound123'"
    )
    print(f"Uruchamiam hotsport: {cmd}")
    subprocess.run(cmd, shell=True)
    print("SafeSound: Hotspot 'SafeSound-Config' aktywny. Hasło: safesound123")

if __name__ == '__main__':
    print("SafeSound: Sprawdzanie stanu sieci...")
    
    # Próbujemy spingować serwer Google (8.8.8.8), by sprawdzić, czy mamy internet
    # Zwraca 0, jeśli jest połączenie, i błąd, jeśli go nie ma
    ping_result = subprocess.run(['ping', '-c', '1', '-W', '3', '8.8.8.8'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    if ping_result.returncode != 0:
        print("SafeSound: Brak połączenia z domowym Wi-Fi. Uruchamiam Hotspot...")
        # Włączamy hotspota za pomocą nmcli (NetworkManager)
        # UWAGA: Nazwa sieci to "SafeSound_Setup", hasło "bezpieczne123"
        subprocess.run(['nmcli', 'device', 'wifi', 'hotspot', 'ifname', 'wlan0', 'ssid', 'SafeSound_Setup', 'password', 'bezpieczne123'], stdout=subprocess.DEVNULL)
    else:
        print("SafeSound: Połączono z domową siecią! Hotspot ominięty.")
        # Dla pewności upewniamy się, że hotspot jest wyłączony, oddając antenę domowemu routerowi
        subprocess.run(['nmcli', 'connection', 'down', 'Hotspot'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
    print("SafeSound: Serwer WWW wystartował!")
    # Uruchamiamy aplikację Flask
    app.run(host='0.0.0.0', port=5000)
