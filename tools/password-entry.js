// Local Studio password setup. The only network payload is an authenticated box.
// The HA origin still needs HTTPS to authenticate the program and the server key.
import {pbkdf2Async} from '@noble/hashes/pbkdf2';
import {hmac} from '@noble/hashes/hmac';
import {sha256} from '@noble/hashes/sha2';
import nacl from 'tweetnacl';

const text = new TextEncoder();
const encode = data => btoa(String.fromCharCode(...data));
const iterations = 600000;

window.knowledgePassword = async password => {
    const normalized = password.normalize('NFKC');
    if ([...normalized].length < 12 || [...normalized].length > 128)
        throw new RangeError('Heslo musí mít 12 až 128 znaků.');
    const salt = crypto.getRandomValues(new Uint8Array(16));
    const input = text.encode(normalized);
    const privateBytes = [input];
    try {
        let key;
        if (crypto.subtle) {
            const material = await crypto.subtle.importKey('raw', input, 'PBKDF2', false, ['deriveBits']);
            key = new Uint8Array(await crypto.subtle.deriveBits(
                {name:'PBKDF2', salt, iterations, hash:'SHA-256'}, material, 256));
        } else {
            // HTTP on a LAN has getRandomValues but often no SubtleCrypto.
            key = await pbkdf2Async(sha256, input, salt, {c:iterations, dkLen:32, asyncTick:12});
        }
        privateBytes.push(key);
        const client = hmac(sha256, key, text.encode('Client Key'));
        const stored = sha256(client);
        const server = hmac(sha256, key, text.encode('Server Key'));
        privateBytes.push(client, stored, server);
        const response = await fetch('api/studio/password-key', {
            cache:'no-store', credentials:'same-origin', redirect:'error'
        });
        if (!response.ok) throw new Error('Znovu otevři Studio v Home Assistantu.');
        const {challenge, publicKey} = await response.json();
        const peer = Uint8Array.from(atob(publicKey), character => character.charCodeAt(0));
        const pair = nacl.box.keyPair();
        const nonce = nacl.randomBytes(nacl.box.nonceLength);
        const packet = text.encode(JSON.stringify({challenge, verifier:{
            iterations, salt:encode(salt), storedKey:encode(stored), serverKey:encode(server)
        }}));
        privateBytes.push(packet, pair.secretKey);
        const sealed = nacl.box(packet, nonce, peer, pair.secretKey);
        return {sealed:encode(sealed), nonce:encode(nonce), publicKey:encode(pair.publicKey)};
    } finally {
        privateBytes.forEach(buffer => buffer.fill(0));
    }
};
