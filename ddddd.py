import os
import json
import sqlite3
import base64
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import win32crypt

def get_chrome_cookies(domain):
    # Path to Chrome's cookies database
    cookie_path = os.path.join(os.environ['LOCALAPPDATA'], 
                              'Google', 'Chrome', 'User Data', 'Default', 'Cookies')
    
    # Create a temporary copy of the database to avoid locking issues
    temp_cookie_path = os.path.join(os.environ['TEMP'], 'chrome_cookies_temp.db')
    with open(cookie_path, 'rb') as f:
        with open(temp_cookie_path, 'wb') as temp_f:
            temp_f.write(f.read())
    
    try:
        # Connect to the database
        conn = sqlite3.connect(temp_cookie_path)
        cursor = conn.cursor()
        
        # Query for cookies from the specified domain
        cursor.execute(f"""
        SELECT name, value, encrypted_value, host_key, path, expires_utc, is_secure, is_httponly
        FROM cookies
        WHERE host_key LIKE '%{domain}%'
        """)
        
        cookies = []
        for name, value, encrypted_value, host_key, path, expires_utc, is_secure, is_httponly in cursor.fetchall():
            cookie = {
                'name': name,
                'value': value,
                'domain': host_key,
                'path': path,
                'expires': expires_utc,
                'secure': bool(is_secure),
                'httpOnly': bool(is_httponly)
            }
            
            # If the cookie value is empty, try to decrypt the encrypted value
            if not value and encrypted_value:
                try:
                    decrypted_value = decrypt_cookie_value(encrypted_value)
                    cookie['value'] = decrypted_value
                except Exception as e:
                    print(f"Failed to decrypt cookie {name}: {e}")
            
            cookies.append(cookie)
        
        return cookies
    
    except Exception as e:
        print(f"Error reading Chrome cookies: {e}")
        return []
    finally:
        conn.close()
        # Clean up the temporary file
        if os.path.exists(temp_cookie_path):
            os.remove(temp_cookie_path)

def decrypt_cookie_value(encrypted_value):
    # Remove the DPAPI prefix if present
    if encrypted_value.startswith(b'v10'):
        encrypted_value = encrypted_value[3:]
    
    # Get the master key from Chrome's Local State
    local_state_path = os.path.join(os.environ['LOCALAPPDATA'], 
                                   'Google', 'Chrome', 'User Data', 'Local State')
    with open(local_state_path, 'r') as f:
        local_state = json.loads(f.read())
    
    master_key = base64.b64decode(local_state['os_crypt']['encrypted_key'])
    master_key = master_key[5:]  # Remove DPAPI prefix
    master_key = win32crypt.CryptUnprotectData(master_key, None, None, None, None)[1]
    
    # Decrypt the cookie value
    iv = encrypted_value[:12]
    tag = encrypted_value[-16:]
    ciphertext = encrypted_value[12:-16]
    
    cipher = Cipher(
        algorithms.AES(master_key),
        modes.GCM(iv, tag),
        backend=default_backend()
    )
    decryptor = cipher.decryptor()
    decrypted_value = decryptor.update(ciphertext) + decryptor.finalize()
    
    return decrypted_value.decode('utf-8')

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python read_chrome_cookies.py <domain>")
        sys.exit(1)
    
    domain = sys.argv[1]
    cookies = get_chrome_cookies(domain)
    
    print(f"Found {len(cookies)} cookies for domain: {domain}")
    for cookie in cookies:
        print(f"Name: {cookie['name']}, Value: {cookie['value']}")
