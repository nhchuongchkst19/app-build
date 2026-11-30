import java.io.*;
import java.security.*;
import java.util.*;
import java.util.jar.*;
// JarFile verification authenticates entries on read, unlike checking the certificate alone.
class VerifyBundle {
  public static void main(String[] args) throws Exception {
    int verified = 0;
    try (JarFile jar = new JarFile(args[0], true)) {
      for (var entry : Collections.list(jar.entries())) {
        if (entry.isDirectory()) continue;
        try (var in = jar.getInputStream(entry)) { in.transferTo(OutputStream.nullOutputStream()); }
        String name = entry.getName().toUpperCase(Locale.ROOT);
        if (name.equals("META-INF/MANIFEST.MF") || name.matches("META-INF/[^/]+\\.(SF|RSA|DSA|EC)")) continue;
        var signers = entry.getCodeSigners();
        if (signers == null || signers.length != 1) throw new SecurityException("Unsigned or multiply signed entry");
        var certificate = signers[0].getSignerCertPath().getCertificates().get(0);
        var hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(certificate.getEncoded()));
        if (!hash.equals(args[1])) throw new SecurityException("Unexpected signer");
        verified++;
      }
    }
    if (verified == 0) throw new SecurityException("Empty bundle");
  }
}
