package com.rafaeltechhub.myxiaomirouter;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Ciphertext is bound to the address and trusted certificate (or explicit HTTP). */
final class Vault {
    private static final String ALIAS="router-login-v1";
    private static SecretKey key(boolean create)throws Exception{
        KeyStore keys=KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        if(keys.containsAlias(ALIAS))return (SecretKey)keys.getKey(ALIAS,null);
        if(!create)throw new java.security.KeyStoreException();
        KeyGenerator generator=KeyGenerator.getInstance("AES","AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes("GCM").setEncryptionPaddings("NoPadding").setKeySize(256).build());
        return generator.generateKey();
    }
    static String seal(String ip,String pin,String password)throws Exception{
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key(true));
        c.updateAAD((ip+"|"+pin).getBytes(UTF_8));
        return Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+"."+Base64.encodeToString(c.doFinal(password.getBytes(UTF_8)),Base64.NO_WRAP);
    }
    static String open(String ip,String pin,String sealed)throws Exception{
        int split=sealed.indexOf('.');
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(sealed.substring(0,split),Base64.NO_WRAP)));
        c.updateAAD((ip+"|"+pin).getBytes(UTF_8));
        return new String(c.doFinal(Base64.decode(sealed.substring(split+1),Base64.NO_WRAP)),UTF_8);
    }
}
