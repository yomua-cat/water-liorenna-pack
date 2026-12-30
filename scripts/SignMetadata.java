import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.Base64;

public final class SignMetadata {
    private SignMetadata() {}

    public static void main(String[] args) throws Exception {
        if (args.length == 3 && args[0].equals("generate")) {
            var pair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
            Files.write(Path.of(args[1]), pair.getPrivate().getEncoded());
            Files.write(Path.of(args[2]), pair.getPublic().getEncoded());
            return;
        }
        if (args.length < 3 || !args[0].equals("sign")) {
            throw new IllegalArgumentException("Invalid metadata signing arguments.");
        }
        PrivateKey key = KeyFactory.getInstance("Ed25519").generatePrivate(
                new PKCS8EncodedKeySpec(Files.readAllBytes(Path.of(args[1]))));
        for (int index = 2; index < args.length; index++) {
            Path source = Path.of(args[index]);
            Signature signer = Signature.getInstance("Ed25519");
            signer.initSign(key);
            signer.update(Files.readAllBytes(source));
            Files.writeString(
                    Path.of(args[index] + ".sig"),
                    Base64.getEncoder().encodeToString(signer.sign()) + "\n");
        }
    }
}
