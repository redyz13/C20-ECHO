import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.util.JavacTask;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;

/** Parse source declarations without compiling, loading or running candidate classes. */
public class JavaTestSourceIndex {
  private static void addType(Map<String, String> index, String name, String path, ClassTree type) {
    if (index.putIfAbsent(name, path) != null) {
      throw new IllegalArgumentException("Ambiguous Java test class");
    }
    for (var member : type.getMembers()) {
      if (member instanceof ClassTree nested) {
        addType(index, name + "$" + nested.getSimpleName(), path, nested);
      }
    }
  }

  public static void main(String[] args) throws Exception {
    if (args.length != 1) throw new IllegalArgumentException("Expected one source root");
    Path root = Path.of(args[0]).toAbsolutePath().normalize();
    Path repo = root.getParent().getParent().getParent().getParent();
    if (!Files.isDirectory(root) || !root.toRealPath().equals(root)) {
      throw new IllegalArgumentException("Invalid Java test source root");
    }
    List<Path> sources = new ArrayList<>();
    long total = 0;
    try (var walk = Files.walk(root)) {
      for (Path path : (Iterable<Path>) walk::iterator) {
        if (Files.isSymbolicLink(path)) throw new IllegalArgumentException("Linked test source path");
        if (!path.getFileName().toString().endsWith(".java")) continue;
        if (!Files.isRegularFile(path) || !path.toRealPath().equals(path)) {
          throw new IllegalArgumentException("Nonregular test source");
        }
        total += Files.size(path);
        if (sources.size() >= 4096 || total > 32_000_000) {
          throw new IllegalArgumentException("Java test source index exceeds bounds");
        }
        sources.add(path);
      }
    }
    if (sources.isEmpty()) throw new IllegalArgumentException("No Java test sources");
    var compiler = ToolProvider.getSystemJavaCompiler();
    if (compiler == null) throw new IllegalStateException("A JDK is required");
    var diagnostics = new DiagnosticCollector<JavaFileObject>();
    Map<String, String> index = new TreeMap<>();
    try (var manager = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
      JavacTask task = (JavacTask) compiler.getTask(null, manager, diagnostics,
          List.of("-proc:none"), null, manager.getJavaFileObjectsFromPaths(sources));
      for (CompilationUnitTree unit : task.parse()) {
        Path source = Path.of(unit.getSourceFile().toUri()).toAbsolutePath().normalize();
        if (!sources.contains(source)) throw new IllegalStateException("Unknown parsed source");
        String relative = repo.relativize(source).toString().replace('\\', '/');
        String prefix = unit.getPackageName() == null ? "" : unit.getPackageName() + ".";
        for (var declaration : unit.getTypeDecls()) {
          if (declaration instanceof ClassTree type) {
            addType(index, prefix + type.getSimpleName(), relative, type);
          }
        }
      }
    }
    if (diagnostics.getDiagnostics().stream().anyMatch(d -> d.getKind() == Diagnostic.Kind.ERROR)) {
      throw new IllegalArgumentException("Unparseable Java test source");
    }
    for (var entry : index.entrySet()) System.out.println(entry.getKey() + "\t" + entry.getValue());
  }
}
