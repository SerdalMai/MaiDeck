package app.maideck.remote;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

final class PcProof {
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final char[] HEX = "0123456789abcdef".toCharArray();

    static String nonce() {
        byte[] bytes = new byte[32];
        RANDOM.nextBytes(bytes);
        return hex(bytes);
    }

    static String sign(String token, String purpose, String authority, String nonce, String suffix)
            throws GeneralSecurityException {
        byte[] key = MessageDigest.getInstance("SHA-256").digest(token.getBytes(StandardCharsets.US_ASCII));
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        String message = "MAIDECK/1\n" + purpose + "\n" + authority + "\n" + nonce + suffix;
        return hex(mac.doFinal(message.getBytes(StandardCharsets.US_ASCII)));
    }

    static boolean matches(String expected, String proof) {
        return proof.matches("[0-9a-f]{64}") && MessageDigest.isEqual(
                expected.getBytes(StandardCharsets.US_ASCII), proof.getBytes(StandardCharsets.US_ASCII));
    }

    private static String hex(byte[] bytes) {
        char[] result = new char[bytes.length * 2];
        for (int i = 0; i < bytes.length; i++) {
            result[i * 2] = HEX[(bytes[i] & 0xff) >>> 4];
            result[i * 2 + 1] = HEX[bytes[i] & 0xf];
        }
        return new String(result);
    }
}
