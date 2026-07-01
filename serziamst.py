#!/usr/bin/env python3
"""
Système de gestion automatique des clients - WireGuard + Asterisk
QR Code 100% compatible avec l'application WireGuard
"""

import os
import sys
import subprocess
import json
import shutil
import socket
import time
import re
import secrets
import random
import sqlite3
import hashlib
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import ipaddress
import base64

try:
    import qrcode
    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

# ============================================
# BANNER SERZIAM-SERVER - Couleurs Guinée
# ============================================
def display_banner():
    """Affiche le banner serziam-server avec les couleurs de la Guinée"""
    
    RED = '\033[91m'
    YELLOW = '\033[93m'
    GREEN = '\033[92m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'
    RESET = '\033[0m'
    
    flag = f"""
    {RED}██████████{RESET} {YELLOW}██████████{RESET} {GREEN}██████████{RESET}
    {RED}██████████{RESET} {YELLOW}██████████{RESET} {GREEN}██████████{RESET}
    {RED}██████████{RESET} {YELLOW}██████████{RESET} {GREEN}██████████{RESET}
    {RED}██████████{RESET} {YELLOW}██████████{RESET} {GREEN}██████████{RESET}
    {RED}██████████{RESET} {YELLOW}██████████{RESET} {GREEN}██████████{RESET}
    """
    
    banner = f"""
    {BOLD}{RED}╔════════════════════════════════════════════════════════════════════════════╗{RESET}
    {BOLD}{RED}║{RESET}                                                                    {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}  {RED}███████{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}███████{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}███████{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}███████{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}███████{RESET}  {RED}███████{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}███████{RESET}  {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {RED}██{RESET}{YELLOW}██{RESET}{GREEN}██{RESET}  {BOLD}{RED}║{RESET}
    {BOLD}{RED}║{RESET}                                                                    {BOLD}{RED}║{RESET}
    {BOLD}{RED}╚════════════════════════════════════════════════════════════════════════════╝{RESET}
    """
    
    version = f"""
    {BOLD}{WHITE}🔐 SERZIAM-SERVER v3.0 - {RED}🇬🇳{YELLOW}🇬🇳{GREEN}🇬🇳{RESET}
    {BOLD}{WHITE}📡 WireGuard VPN - QR Code 100% compatible{RESET}
    """
    
    print("\n" + "="*80)
    print(flag)
    print(banner)
    print(version)
    print("="*80)


class AccessCodeManager:
    """Gestionnaire des codes d'accès avec SQLite"""
    
    def __init__(self, db_path: str = "access_codes.db"):
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self._init_database()
        
    def _init_database(self):
        self.conn = sqlite3.connect(self.db_path)
        self.cursor = self.conn.cursor()
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS access_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                code_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                used_at TIMESTAMP,
                expiry_date TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                used_by TEXT
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS active_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code_id INTEGER,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                FOREIGN KEY (code_id) REFERENCES access_codes(id)
            )
        ''')
        
        self.conn.commit()

    def validate_code_format(self, code: str) -> bool:
        pattern = r'^1[A-Za-z]{3}9[A-Za-z]{3}9[A-Za-z]{3}5$'
        return re.match(pattern, code) is not None

    def hash_code(self, code: str) -> str:
        return hashlib.sha256(code.encode()).hexdigest()

    def is_code_used(self, code: str) -> bool:
        code_hash = self.hash_code(code)
        self.cursor.execute(
            "SELECT id FROM access_codes WHERE code_hash = ? AND is_active = 1",
            (code_hash,)
        )
        return self.cursor.fetchone() is not None

    def add_code(self, code: str, used_by: str = "system") -> bool:
        if not self.validate_code_format(code) or self.is_code_used(code):
            return False
        
        code_hash = self.hash_code(code)
        expiry_date = datetime.now() + timedelta(days=30)
        
        try:
            self.cursor.execute(
                """INSERT INTO access_codes 
                   (code, code_hash, used_at, expiry_date, used_by, is_active)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (code, code_hash, datetime.now(), expiry_date, used_by, 1)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def activate_session(self, code: str) -> Optional[int]:
        if not self.validate_code_format(code) or self.is_code_used(code):
            return None
        
        if not self.add_code(code):
            return None
        
        code_hash = self.hash_code(code)
        self.cursor.execute(
            "SELECT id FROM access_codes WHERE code_hash = ?",
            (code_hash,)
        )
        result = self.cursor.fetchone()
        if not result:
            return None
        
        code_id = result[0]
        expires_at = datetime.now() + timedelta(days=30)
        
        self.cursor.execute(
            """INSERT INTO active_sessions 
               (code_id, started_at, expires_at, is_active)
               VALUES (?, ?, ?, ?)""",
            (code_id, datetime.now(), expires_at, 1)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def check_session_valid(self) -> bool:
        self.cursor.execute(
            """SELECT id, expires_at FROM active_sessions 
               WHERE is_active = 1 
               ORDER BY started_at DESC LIMIT 1"""
        )
        result = self.cursor.fetchone()
        
        if not result:
            return False
        
        session_id, expires_at = result
        expires_at = datetime.fromisoformat(expires_at.replace(' ', 'T'))
        
        if datetime.now() > expires_at:
            self.cursor.execute(
                "UPDATE active_sessions SET is_active = 0 WHERE id = ?",
                (session_id,)
            )
            self.conn.commit()
            return False
        
        return True

    def get_session_info(self) -> Optional[Dict]:
        self.cursor.execute(
            """SELECT s.id, s.started_at, s.expires_at, c.code 
               FROM active_sessions s
               JOIN access_codes c ON s.code_id = c.id
               WHERE s.is_active = 1 
               ORDER BY s.started_at DESC LIMIT 1"""
        )
        result = self.cursor.fetchone()
        
        if not result:
            return None
        
        session_id, started_at, expires_at, code = result
        expires = datetime.fromisoformat(expires_at.replace(' ', 'T'))
        now = datetime.now()
        remaining = expires - now
        
        return {
            'id': session_id,
            'code': code,
            'started_at': started_at,
            'expires_at': expires_at,
            'remaining_days': remaining.days,
            'remaining_hours': remaining.seconds // 3600,
            'remaining_minutes': (remaining.seconds % 3600) // 60
        }

    def close(self):
        if self.conn:
            self.conn.close()


class AsteriskWireGuardManager:
    """Gestionnaire principal avec QR Code WireGuard 100% compatible"""
    
    def __init__(self):
        self.access_manager = AccessCodeManager()
        
        self.local_ip = self._get_local_ip()
        self.public_ip = self._get_public_ip()
        self.local_subnet = self._get_local_subnet()
        
        # Configuration WireGuard
        self.wg_base_dir = Path("/etc/wireguard")
        self.wg_interface = "wg0"
        self.wg_port = 51820
        self.wg_subnet = "10.10.10.0/24"
        self.wg_network = ipaddress.ip_network(self.wg_subnet, strict=False)
        
        # Configuration Asterisk
        self.asterisk_config_dir = Path("/etc/asterisk")
        self.pjsip_conf = self.asterisk_config_dir / "pjsip.conf"
        self.extensions_conf = self.asterisk_config_dir / "extensions.conf"
        self.http_conf = self.asterisk_config_dir / "http.conf"
        self.rtp_conf = self.asterisk_config_dir / "rtp.conf"
        
        # Fichiers de stockage
        self.clients_db = Path("wireguard_clients.json")
        self.clients_dir = Path("wireguard_clients")
        self.clients_dir.mkdir(exist_ok=True)
        
        # Clés du serveur
        self.server_private_key = None
        self.server_public_key = None
        self._load_server_keys()
        
        # Clients existants
        self.clients = {}
        self._load_clients()
        
        self.services_active = False
        
        # Afficher le banner au démarrage
        display_banner()
        
        print(f"📍 IP Locale: {self.local_ip}")
        print(f"🌍 IP Publique: {self.public_ip or 'Non détectée'}")
        print("="*80)

    def _get_local_ip(self) -> str:
        try:
            result = subprocess.run(["ip", "route", "show", "default"], 
                                  capture_output=True, text=True)
            for line in result.stdout.split('\n'):
                if 'default' in line:
                    parts = line.split()
                    if len(parts) > 4:
                        interface = parts[4]
                        result2 = subprocess.run(
                            ["ip", "addr", "show", interface],
                            capture_output=True, text=True
                        )
                        for line2 in result2.stdout.split('\n'):
                            if 'inet ' in line2 and '127.0.0' not in line2:
                                return line2.strip().split()[1].split('/')[0]
        except:
            pass
        
        try:
            result = subprocess.run(["ip", "addr", "show"], 
                                  capture_output=True, text=True)
            for line in result.stdout.split('\n'):
                if 'inet ' in line and '127.0.0' not in line:
                    return line.strip().split()[1].split('/')[0]
        except:
            pass
        
        return "192.168.1.100"

    def _get_public_ip(self) -> Optional[str]:
        try:
            import requests
            services = [
                "https://api.ipify.org",
                "https://ifconfig.me/ip",
                "https://icanhazip.com"
            ]
            for service in services:
                try:
                    response = requests.get(service, timeout=5)
                    if response.status_code == 200:
                        ip = response.text.strip()
                        if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', ip):
                            return ip
                except:
                    continue
        except:
            pass
        return None

    def _get_local_subnet(self) -> str:
        if self.local_ip == "127.0.0.1":
            return "127.0.0.0/8"
        parts = self.local_ip.split('.')
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"

    def _get_next_ip(self) -> str:
        used_ips = set()
        for client in self.clients.values():
            used_ips.add(client.get('wireguard_ip'))
        
        for i in range(2, 255):
            ip = str(self.wg_network[i])
            if ip not in used_ips:
                return ip
        raise Exception("Plus d'IP disponibles dans le sous-réseau")

    def _generate_phone_number(self) -> str:
        prefix = "660"
        suffix = ''.join(str(random.randint(0, 9)) for _ in range(6))
        number = prefix + suffix
        
        used_numbers = set()
        for client in self.clients.values():
            used_numbers.add(client.get('phone_number'))
        
        while number in used_numbers:
            suffix = ''.join(str(random.randint(0, 9)) for _ in range(6))
            number = prefix + suffix
        
        return number

    def _generate_contact(self, name: str, phone_number: str = None, wg_ip: str = None) -> str:
        if phone_number and wg_ip:
            contact = f"{name} <{phone_number}@{wg_ip}>"
        elif phone_number:
            contact = f"{name} <{phone_number}@wireguard>"
        elif wg_ip:
            contact = f"{name} <{wg_ip}>"
        else:
            contact = name
        return contact

    def _generate_password(self) -> str:
        chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*"
        return ''.join(secrets.choice(chars) for _ in range(12))

    def _load_server_keys(self):
        wg_conf = self.wg_base_dir / f"{self.wg_interface}.conf"
        if wg_conf.exists():
            try:
                with open(wg_conf, 'r') as f:
                    content = f.read()
                    match = re.search(r'PrivateKey\s*=\s*(\S+)', content)
                    if match:
                        self.server_private_key = match.group(1)
                        self.server_public_key = subprocess.run(
                            ["wg", "pubkey"], 
                            input=self.server_private_key,
                            capture_output=True, text=True, check=True
                        ).stdout.strip()
            except:
                pass
        
        if not self.server_private_key:
            self.server_private_key, self.server_public_key = self._generate_wireguard_keys()
            self._save_server_keys()

    def _save_server_keys(self):
        wg_conf = self.wg_base_dir / f"{self.wg_interface}.conf"
        wg_conf.parent.mkdir(parents=True, exist_ok=True)
        
        config = f"""[Interface]
PrivateKey = {self.server_private_key}
Address = {str(self.wg_network[1])}/24
ListenPort = {self.wg_port}
SaveConfig = true
"""
        
        with open(wg_conf, 'w') as f:
            f.write(config)
        os.chmod(wg_conf, 0o600)

    def _generate_wireguard_keys(self) -> Tuple[str, str]:
        if not shutil.which("wg"):
            raise Exception("WireGuard non installé")
        
        private_key = subprocess.run(
            ["wg", "genkey"], 
            capture_output=True, text=True, check=True
        ).stdout.strip()
        
        public_key = subprocess.run(
            ["wg", "pubkey"], 
            input=private_key, 
            capture_output=True, text=True, check=True
        ).stdout.strip()
        
        return private_key, public_key

    def _generate_psk(self) -> str:
        return subprocess.run(
            ["wg", "genpsk"], 
            capture_output=True, text=True, check=True
        ).stdout.strip()

    def _run_command(self, command: List[str], check: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run(command, capture_output=True, text=True)
        if check and result.returncode != 0:
            raise Exception(f"Commande échouée: {' '.join(command)}")
        return result

    def _load_clients(self):
        if self.clients_db.exists():
            try:
                with open(self.clients_db, 'r') as f:
                    self.clients = json.load(f)
            except:
                self.clients = {}

    def _save_clients(self):
        with open(self.clients_db, 'w') as f:
            json.dump(self.clients, f, indent=2)

    def _generate_wireguard_config(self, client_data: Dict) -> str:
        """
        Génère la configuration WireGuard au format standard
        Compatible avec l'import dans l'application WireGuard
        """
        endpoint = self.public_ip or self.local_ip
        
        config = f"""[Interface]
PrivateKey = {client_data['private_key']}
Address = {client_data['wireguard_ip']}/32
DNS = 8.8.8.8

[Peer]
PublicKey = {self.server_public_key}
PresharedKey = {client_data['preshared_key']}
Endpoint = {endpoint}:{self.wg_port}
AllowedIPs = {self.wg_subnet}
PersistentKeepalive = 25
"""
        return config

    def _display_qr_in_terminal(self, config_data: str, client_name: str = None):
        """
        Affiche le QR Code dans le terminal - 100% compatible WireGuard
        """
        print("\n" + "="*80)
        print(f"📱 QR CODE WIREGUARD - {client_name or 'Client'}")
        print("="*80)
        print("🔹 Scannez ce QR Code avec l'application WireGuard")
        print("🔹 L'import est automatique et 100% compatible")
        print("="*80)
        
        # Méthode 1: qrencode (recommandé pour WireGuard)
        if shutil.which("qrencode"):
            try:
                # Créer un fichier temporaire avec la config
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w', suffix='.conf', delete=False) as tmp:
                    tmp.write(config_data)
                    tmp_path = tmp.name
                
                # Générer le QR Code à partir du fichier
                process = subprocess.Popen(
                    ["qrencode", "-t", "ANSI", "-o", "/dev/stdout", "-r", tmp_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                output, error = process.communicate()
                
                # Nettoyer le fichier temporaire
                os.unlink(tmp_path)
                
                if output and process.returncode == 0:
                    print(output)
                    print("\n" + "="*80)
                    print("✅ QR Code WireGuard prêt à être scanné")
                    print("📱 Ouvrez WireGuard > '+' > 'Scanner un QR Code'")
                    print("="*80)
                    return
            except Exception as e:
                pass
        
        # Méthode 2: qrcode Python
        if QRCODE_AVAILABLE:
            try:
                import qrcode
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=2,
                    border=2,
                )
                qr.add_data(config_data)
                qr.make(fit=True)
                
                # Afficher en ASCII
                qr.print_ascii()
                
                print("\n" + "="*80)
                print("✅ QR Code WireGuard prêt à être scanné")
                print("📱 Ouvrez WireGuard > '+' > 'Scanner un QR Code'")
                print("="*80)
                return
            except:
                pass
        
        # Méthode 3: Fallback - Afficher la configuration
        print("⚠️  Impossible de générer le QR Code")
        print("📋 Configuration WireGuard (copiez dans l'application):")
        print("-" * 40)
        print(config_data)
        print("-" * 40)

    def _save_qr_code_image(self, config_data: str, client_id: str):
        """
        Sauvegarde le QR Code en image PNG - 100% compatible WireGuard
        """
        client_dir = self.clients_dir / client_id
        qr_file = client_dir / "qr_wireguard.png"
        
        # Méthode 1: qrencode
        if shutil.which("qrencode"):
            try:
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w', suffix='.conf', delete=False) as tmp:
                    tmp.write(config_data)
                    tmp_path = tmp.name
                
                subprocess.run(
                    ["qrencode", "-o", str(qr_file), "-r", tmp_path],
                    check=True,
                    capture_output=True
                )
                os.unlink(tmp_path)
                
                if qr_file.exists():
                    print(f"   📱 QR Code sauvegardé: {qr_file}")
                    return str(qr_file)
            except:
                pass
        
        # Méthode 2: qrcode Python
        if QRCODE_AVAILABLE:
            try:
                import qrcode
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=10,
                    border=4,
                )
                qr.add_data(config_data)
                qr.make(fit=True)
                
                img = qr.make_image(fill_color="black", back_color="white")
                img.save(qr_file)
                
                if qr_file.exists():
                    print(f"   📱 QR Code sauvegardé: {qr_file}")
                    return str(qr_file)
            except:
                pass
        
        return None

    def configure_asterisk_complete(self):
        """Configure COMPLÈTEMENT Asterisk avec tous les clients"""
        
        # 1. Configuration HTTP/WebSocket
        http_config = f"""; http.conf - Configuration automatique
[general]
enabled=yes
bindaddr={self.local_ip}
bindport=8088
tlsenable=yes
tlsbindaddr={self.local_ip}:8089
tlscertfile=/etc/asterisk/keys/asterisk.pem
tlsprivatekey=/etc/asterisk/keys/asterisk.pem
websocket_enabled=yes
"""
        with open(self.http_conf, 'w') as f:
            f.write(http_config)
        
        # 2. Configuration RTP
        rtp_config = f"""; rtp.conf - Configuration automatique
[general]
rtpstart=10000
rtpend=20000
icesupport=yes
stunaddr=stun.l.google.com:19302
"""
        with open(self.rtp_conf, 'w') as f:
            f.write(rtp_config)
        
        # 3. Configuration PJSIP
        pjsip_config = """; pjsip.conf - Configuration automatique

[transport-udp]
type=transport
protocol=udp
bind=0.0.0.0
local_net=192.168.0.0/16
local_net=10.0.0.0/8
local_net=10.10.10.0/24

[transport-wss]
type=transport
protocol=wss
bind=0.0.0.0:8089
local_net=192.168.0.0/16
local_net=10.0.0.0/8
local_net=10.10.10.0/24
cert_file=/etc/asterisk/keys/asterisk.pem
priv_key_file=/etc/asterisk/keys/asterisk.pem

[transport-wg]
type=transport
protocol=udp
bind=0.0.0.0
local_net=10.10.10.0/24
"""
        
        # Ajouter chaque client
        for client_id, client_data in self.clients.items():
            phone_number = client_data['phone_number']
            password = client_data['password']
            wg_ip = client_data['wireguard_ip']
            name = client_data['name']
            contact = client_data.get('contact', self._generate_contact(name, phone_number, wg_ip))
            
            pjsip_config += f"""
; Client: {name} (ID: {client_id})
; Contact: {contact}
; Mot de passe: {password}
[{phone_number}]
type=endpoint
context=default
disallow=all
allow=ulaw,alaw,g722
allow=h264,vp8
auth={phone_number}-auth
aors={phone_number}
transport=transport-udp,transport-wg,transport-wss
webrtc=yes
use_avpf=yes
media_encryption=sdes
ice_support=yes
dtls_verify=fingerprint
dtls_cert_file=/etc/asterisk/keys/asterisk.pem
dtls_setup=actpass
rtcp_mux=yes
direct_media=no
rtp_symmetric=yes
rewrite_contact=yes
callerid={contact}
mailbox={phone_number}

[{phone_number}-auth]
type=auth
auth_type=userpass
password={password}
username={phone_number}

[{phone_number}]
type=aor
max_contacts=1
contact={wg_ip}:5060
qualify_frequency=30
"""
        
        with open(self.pjsip_conf, 'w') as f:
            f.write(pjsip_config)
        
        # 4. Configuration EXTENSIONS
        extensions_config = f"""; extensions.conf - Configuration automatique
; Généré le {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
; Nombre de clients: {len(self.clients)}

[globals]

[default]
"""
        
        for client_id, client_data in self.clients.items():
            phone_number = client_data['phone_number']
            name = client_data['name']
            wg_ip = client_data['wireguard_ip']
            password = client_data['password']
            contact = client_data.get('contact', self._generate_contact(name, phone_number, wg_ip))
            
            extensions_config += f"""
; ========================================
; Client: {name}
; Numéro: {phone_number}
; Contact: {contact}
; IP WireGuard: {wg_ip}
; Mot de passe: {password}
; ========================================

; Appel entrant vers {name}
exten => {phone_number},1,NoOp(Appel entrant pour {name} ({phone_number}) depuis {wg_ip})
same => n,Answer()
same => n,Playback(welcome)
same => n,Dial(PJSIP/{phone_number}, 30, r)
same => n,Hangup()

; Appel sortant pour {name}
exten => _{phone_number}X.,1,NoOp(Appel sortant de {name} vers ${{EXTEN}})
same => n,Dial(PJSIP/${{EXTEN}}, 30, r)
same => n,Hangup()

; Répertoire client {name}
exten => {phone_number},1,NoOp({name} appelé)
same => n,Dial(PJSIP/{phone_number}, 30, r)
same => n,Hangup()
"""
        
        extensions_config += """
; ========================================
; Règles génériques
; ========================================

; Appel vers un autre client 660XXXXXX
exten => _660XXXXXX,1,NoOp(Appel vers ${EXTEN})
same => n,Dial(PJSIP/${EXTEN}, 30, r)
same => n,Hangup()

; Message d'erreur pour numéros invalides
exten => _X.,1,NoOp(Numéro invalide: ${EXTEN})
same => n,Playback(impossible)
same => n,Hangup()
"""
        
        with open(self.extensions_conf, 'w') as f:
            f.write(extensions_config)

    def configure_wireguard_complete(self):
        """Configure COMPLÈTEMENT WireGuard avec tous les clients"""
        
        wg_conf = self.wg_base_dir / f"{self.wg_interface}.conf"
        
        config = f"""[Interface]
PrivateKey = {self.server_private_key}
Address = {str(self.wg_network[1])}/24
ListenPort = {self.wg_port}
SaveConfig = true
"""
        
        for client_id, client_data in self.clients.items():
            config += f"""
; Client: {client_data['name']} (ID: {client_id})
; Numéro: {client_data['phone_number']}
; Contact: {client_data.get('contact', self._generate_contact(client_data['name'], client_data['phone_number'], client_data['wireguard_ip']))}
[Peer]
PublicKey = {client_data['public_key']}
PresharedKey = {client_data['preshared_key']}
AllowedIPs = {client_data['wireguard_ip']}/32
PersistentKeepalive = 25
"""
        
        with open(wg_conf, 'w') as f:
            f.write(config)
        os.chmod(wg_conf, 0o600)

    def _start_services(self):
        try:
            self._run_command(["wg-quick", "up", self.wg_interface], check=False)
        except:
            pass
        
        try:
            if shutil.which("systemctl"):
                self._run_command(["systemctl", "start", "asterisk"], check=False)
            else:
                self._run_command(["service", "asterisk", "start"], check=False)
        except:
            pass
        
        self.services_active = True

    def _reload_services(self):
        if not self.services_active:
            return
        
        try:
            self._run_command(["wg", "syncconf", self.wg_interface, 
                             str(self.wg_base_dir / f"{self.wg_interface}.conf")], check=False)
        except:
            pass
        
        try:
            self._run_command(["asterisk", "-rx", "module reload"], check=False)
            self._run_command(["asterisk", "-rx", "dialplan reload"], check=False)
        except:
            pass

    def add_client_interactive(self):
        """Ajoute un client - Saisie UNIQUEMENT du nom"""
        print("\n" + "="*80)
        print("📱 AJOUT D'UN NOUVEAU CLIENT")
        print("="*80)
        print(f"{'🔹 Seul le nom est demandé - QR Code WireGuard 100% compatible':^80}")
        print("="*80)
        
        while True:
            name = input("👤 Nom du client: ").strip()
            if name:
                break
            print("❌ Le nom est obligatoire")
        
        # Tout le reste est généré automatiquement
        phone_number = self._generate_phone_number()
        password = self._generate_password()
        wireguard_ip = self._get_next_ip()
        contact = self._generate_contact(name, phone_number, wireguard_ip)
        
        print("\n" + "="*80)
        print("📋 RÉCAPITULATIF - AUTO-GÉNÉRATION")
        print("="*80)
        print(f"   👤 Nom: {name}")
        print(f"   📞 Numéro auto-généré: {phone_number}")
        print(f"   🔑 Mot de passe auto-généré: {password}")
        print(f"   📇 Contact auto-généré: {contact}")
        print(f"   🌐 IP WireGuard auto-générée: {wireguard_ip}")
        print("="*80)
        
        confirm = input("✅ Confirmer l'ajout ? (o/N): ").strip().lower()
        if confirm != 'o':
            print("❌ Ajout annulé")
            return None
        
        return self.add_client(name, phone_number, password, contact, wireguard_ip)

    def add_client(self, name: str, phone_number: str = None, password: str = None, 
                   contact: str = None, wireguard_ip: str = None) -> Dict:
        """Ajoute un nouveau client avec configuration automatique"""
        
        print(f"\n📱 Ajout du client: {name}")
        
        if not phone_number:
            phone_number = self._generate_phone_number()
            print(f"   📞 Numéro auto-généré: {phone_number}")
        
        if not password:
            password = self._generate_password()
            print(f"   🔑 Mot de passe auto-généré: {password}")
        
        if not wireguard_ip:
            wireguard_ip = self._get_next_ip()
            print(f"   🌐 IP WireGuard auto-générée: {wireguard_ip}")
        
        if not contact:
            contact = self._generate_contact(name, phone_number, wireguard_ip)
            print(f"   📇 Contact auto-généré: {contact}")
        
        private_key, public_key = self._generate_wireguard_keys()
        preshared_key = self._generate_psk()
        
        client_id = f"client_{int(time.time())}"
        
        client_data = {
            "id": client_id,
            "name": name,
            "phone_number": phone_number,
            "password": password,
            "wireguard_ip": wireguard_ip,
            "contact": contact,
            "private_key": private_key,
            "public_key": public_key,
            "preshared_key": preshared_key,
            "created_at": datetime.now().isoformat(),
            "last_active": None
        }
        
        self.clients[client_id] = client_data
        self._save_clients()
        
        self.configure_wireguard_complete()
        self.configure_asterisk_complete()
        self._reload_services()
        
        self._generate_client_files(client_id, client_data)
        self._display_client_info(client_data)
        
        return client_data

    def _generate_client_files(self, client_id: str, client_data: Dict):
        client_dir = self.clients_dir / client_id
        client_dir.mkdir(exist_ok=True)
        
        # Générer la configuration WireGuard standard
        wg_config = self._generate_wireguard_config(client_data)
        
        # Sauvegarder le fichier de configuration
        wg_file = client_dir / "wg-client.conf"
        with open(wg_file, 'w') as f:
            f.write(wg_config)
        
        # Générer et sauvegarder le QR Code
        self._save_qr_code_image(wg_config, client_id)
        
        # Fichier d'informations
        info_file = client_dir / "info.txt"
        with open(info_file, 'w') as f:
            f.write(f"""========================================
📱 INFORMATIONS CLIENT - SERZIAM-SERVER
========================================

👤 INFORMATIONS PERSONNELLES
---------------------------
Nom: {client_data['name']}
ID: {client_id}
Contact: {client_data['contact']}
Créé le: {client_data['created_at']}

📞 NUMÉRO DE TÉLÉPHONE
---------------------------
Numéro: {client_data['phone_number']}
Mot de passe: {client_data['password']}

🔑 CLÉS WIREGUARD
---------------------------
Clé privée: {client_data['private_key']}
Clé publique: {client_data['public_key']}
Clé pré-partagée: {client_data['preshared_key']}

📡 CONNEXION VPN (WireGuard)
---------------------------
Serveur: {self.public_ip or self.local_ip}
Port: {self.wg_port}
IP VPN: {client_data['wireguard_ip']}
Réseau: {self.wg_subnet}

📱 IMPORTATION WIREGUARD
---------------------------
1. Ouvrez l'application WireGuard
2. Appuyez sur le bouton "+" (Ajouter)
3. Sélectionnez "Scanner un QR Code"
4. Scannez le QR Code (qr_wireguard.png)
5. Activez la connexion

OU IMPORTATION MANUELLE:
1. Ouvrez l'application WireGuard
2. Appuyez sur le bouton "+" (Ajouter)
3. Sélectionnez "Importer depuis un fichier"
4. Sélectionnez le fichier wg-client.conf

📋 CONFIGURATION ASTERISK
---------------------------
Extension: {client_data['phone_number']}
Contact: {client_data['contact']}
IP WireGuard: {client_data['wireguard_ip']}

💻 UTILISATION
---------------------------
1. Connectez-vous au VPN WireGuard
2. Configurez votre client SIP avec:
   - Serveur: {client_data['wireguard_ip']}
   - Numéro: {client_data['phone_number']}
   - Mot de passe: {client_data['password']}
   - Nom: {client_data['name']}

🔐 SERZIAM-SERVER v3.0 - 🇬🇳
""")
        
        print(f"   ✅ Fichiers client générés: {client_dir}")

    def _display_client_info(self, client_data: Dict):
        print("\n" + "="*80)
        print("✅ CLIENT AJOUTÉ AVEC SUCCÈS")
        print("="*80)
        print(f"\n👤 INFORMATIONS CLIENT:")
        print(f"   Nom: {client_data['name']}")
        print(f"   ID: {client_data['id']}")
        print(f"   Contact: {client_data['contact']}")
        print(f"\n📞 NUMÉRO DE TÉLÉPHONE:")
        print(f"   Numéro: {client_data['phone_number']}")
        print(f"   Mot de passe: {client_data['password']}")
        print(f"\n🔑 CLÉS WIREGUARD:")
        print(f"   Clé publique: {client_data['public_key']}")
        print(f"   IP WireGuard: {client_data['wireguard_ip']}")
        print(f"\n📡 CONNEXION VPN:")
        print(f"   Serveur: {self.public_ip or self.local_ip}")
        print(f"   Port: {self.wg_port}")
        print(f"\n📋 CONFIGURATION ASTERISK:")
        print(f"   Extension: {client_data['phone_number']}")
        print(f"   Contact: {client_data['contact']}")
        print(f"   IP WireGuard: {client_data['wireguard_ip']}")
        print(f"\n📁 FICHIERS GÉNÉRÉS:")
        print(f"   Configuration: wireguard_clients/{client_data['id']}/wg-client.conf")
        print(f"   QR Code: wireguard_clients/{client_data['id']}/qr_wireguard.png")
        print(f"   Informations: wireguard_clients/{client_data['id']}/info.txt")
        
        # Afficher le QR Code dans le terminal
        wg_config = self._generate_wireguard_config(client_data)
        self._display_qr_in_terminal(wg_config, client_data['name'])
        
        print("\n" + "="*80)
        print("✅ Configuration automatique terminée")
        print("📱 Scannez le QR Code avec l'application WireGuard")
        print(f"📇 Contact: {client_data['contact']}")
        print(f"🔑 Mot de passe: {client_data['password']}")
        print("🇬🇳 SERZIAM-SERVER v3.0 - Couleurs de la Guinée")
        print("="*80)

    def list_clients(self):
        """Liste tous les clients"""
        if not self.clients:
            print("\n❌ Aucun client configuré")
            return
        
        print("\n👥 CLIENTS CONFIGURÉS - SERZIAM-SERVER 🇬🇳")
        print("-"*120)
        print(f"{'Nom':<15} | {'Numéro':<12} | {'IP VPN':<13} | {'Mot de passe':<15} | {'QR Code':<10} | {'Contact':<30}")
        print("-"*120)
        for client_id, client_data in self.clients.items():
            contact = client_data.get('contact', 'N/A')[:30]
            password = client_data.get('password', 'N/A')
            qr_exists = "✅" if (self.clients_dir / client_id / "qr_wireguard.png").exists() else "❌"
            print(f"  {client_data['name']:<13} | {client_data['phone_number']:<10} | {client_data['wireguard_ip']:<11} | {password:<13} | {qr_exists:<8} | {contact:<30}")
        print("-"*120)

    def remove_client_interactive(self):
        """Supprime un client"""
        if not self.clients:
            print("\n❌ Aucun client à supprimer")
            return
        
        print("\n👥 CLIENTS EXISTANTS - SERZIAM-SERVER 🇬🇳")
        for client_id, client_data in self.clients.items():
            contact = client_data.get('contact', 'N/A')
            print(f"   {client_id} - {client_data['name']} ({client_data['phone_number']}) - Contact: {contact}")
        
        client_id = input("\n🗑️  ID du client à supprimer: ").strip()
        
        if client_id not in self.clients:
            print("❌ Client non trouvé")
            return
        
        client_data = self.clients[client_id]
        confirm = input(f"✅ Supprimer {client_data['name']} ({client_data['phone_number']}) ? (o/N): ").strip().lower()
        
        if confirm != 'o':
            print("❌ Suppression annulée")
            return
        
        del self.clients[client_id]
        self._save_clients()
        
        client_dir = self.clients_dir / client_id
        if client_dir.exists():
            shutil.rmtree(client_dir)
        
        self.configure_wireguard_complete()
        self.configure_asterisk_complete()
        self._reload_services()
        
        print(f"   ✅ Client {client_data['name']} supprimé")


def check_and_activate_code(manager):
    """Vérifie et active le code d'accès si nécessaire"""
    if manager.access_manager.check_session_valid():
        session_info = manager.access_manager.get_session_info()
        print(f"\n✅ Session active trouvée!")
        print(f"📅 Code: {session_info['code']}")
        print(f"⏳ Expire dans: {session_info['remaining_days']} jours")
        manager._start_services()
        return True
    else:
        print("\n⚠️  Aucune session active trouvée")
        print("🔑 Veuillez entrer un code d'accès")
        print("📋 Format: 1XXX9XXX9XXX5")
        
        code = input("Code: ").strip()
        
        if manager.access_manager.validate_code_format(code):
            if not manager.access_manager.is_code_used(code):
                session_id = manager.access_manager.activate_session(code)
                if session_id:
                    print("✅ Code d'accès valide!")
                    print("📅 Session activée pour 30 jours")
                    manager._start_services()
                    return True
                else:
                    print("❌ Erreur lors de l'activation")
                    return False
            else:
                print("❌ Code déjà utilisé!")
                return False
        else:
            print("❌ Format invalide!")
            return False


def main():
    """Fonction principale"""
    
    if os.geteuid() != 0:
        print("⚠️  Ce script nécessite des droits root")
        print("   Essayez: sudo ./serziam.py")
        sys.exit(1)
    
    manager = AsteriskWireGuardManager()
    
    if not check_and_activate_code(manager):
        print("\n❌ Impossible d'activer les services")
        sys.exit(1)
    
    if not manager.services_active:
        print("\n❌ Services non actifs")
        sys.exit(1)
    
    while True:
        print("\n" + "="*80)
        print("📋 MENU PRINCIPAL - SERZIAM-SERVER 🇬🇳")
        print("="*80)
        print("1. Ajouter un client (QR Code WireGuard 100% compatible)")
        print("2. Lister les clients")
        print("3. Supprimer un client")
        print("4. Quitter")
        print("="*80)
        print("💡 Seul le nom est demandé - QR Code généré automatiquement")
        print("📱 Scannez le QR Code avec l'application WireGuard")
        print("="*80)
        
        choice = input("Votre choix (1-4): ").strip()
        
        if choice == '1':
            manager.add_client_interactive()
        
        elif choice == '2':
            manager.list_clients()
        
        elif choice == '3':
            manager.remove_client_interactive()
        
        elif choice == '4':
            print("\n👋 Au revoir! 🇬🇳")
            break
        
        else:
            print("❌ Choix invalide")


if __name__ == "__main__":
    main()