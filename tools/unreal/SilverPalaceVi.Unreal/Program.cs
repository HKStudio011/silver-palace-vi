namespace SilverPalaceVi.Unreal;

using System.Text;

public static class Program
{
    public static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.InputEncoding = Encoding.UTF8;
        if (args.Length != 5 || args[0] != "inventory" || args[1] != "--game-root" || args[3] != "--output")
        {
            Console.Error.WriteLine("usage: SilverPalaceVi.Unreal inventory --game-root <path> --output <report.json>");
            return 2;
        }

        string gameRoot;
        string output;
        try
        {
            gameRoot = Path.GetFullPath(args[2]);
            output = Path.GetFullPath(args[4]);
            if (!Directory.Exists(gameRoot))
                throw new DirectoryNotFoundException("Game root does not exist.");
            if (IsLink(output))
                throw new ArgumentException("Output must not be a link.");
            gameRoot = ResolveExistingLinks(gameRoot);
            output = ResolveExistingLinks(output);
            if (IsInside(gameRoot, output))
                throw new ArgumentException("Output must be outside the game root.");
        }
        catch (Exception error) when (error is ArgumentException or IOException or UnauthorizedAccessException or NotSupportedException)
        {
            Console.Error.WriteLine($"error: {error.Message}");
            return 2;
        }

        try
        {
            using var session = new CueArchiveSession(gameRoot);
            var report = CommandHandlers.BuildInventory(session);
            CommandHandlers.WriteInventory(report, output);
            return report.Status == "PASS" ? 0 : 1;
        }
        catch (Exception error)
        {
            try
            {
                CommandHandlers.WriteInventory(CommandHandlers.Blocked(error.Message), output);
            }
            catch (Exception writeError)
            {
                Console.Error.WriteLine($"error: {writeError.Message}");
                return 2;
            }
            Console.Error.WriteLine($"error: {error.Message}");
            return 1;
        }
    }

    private static bool IsLink(string path)
    {
        try
        {
            return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
            return false;
        }
    }

    private static string ResolveExistingLinks(string path)
    {
        var fullPath = Path.GetFullPath(path);
        var root = Path.GetPathRoot(fullPath) ?? string.Empty;
        var resolved = root;
        foreach (var segment in fullPath[root.Length..].Split(
                     [Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar],
                     StringSplitOptions.RemoveEmptyEntries))
        {
            resolved = Path.Combine(resolved, segment);
            if (Directory.Exists(resolved))
            {
                var directory = new DirectoryInfo(resolved);
                if (directory.LinkTarget is not null)
                    resolved = directory.ResolveLinkTarget(true)?.FullName ?? resolved;
            }
            else if (File.Exists(resolved))
            {
                var file = new FileInfo(resolved);
                if (file.LinkTarget is not null)
                    resolved = file.ResolveLinkTarget(true)?.FullName ?? resolved;
            }
        }
        return resolved;
    }

    private static bool IsInside(string gameRoot, string output)
    {
        var relative = Path.GetRelativePath(gameRoot, output);
        return relative == "." || (!Path.IsPathRooted(relative) &&
            !relative.Equals("..", StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.DirectorySeparatorChar, StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.AltDirectorySeparatorChar, StringComparison.Ordinal));
    }
}
