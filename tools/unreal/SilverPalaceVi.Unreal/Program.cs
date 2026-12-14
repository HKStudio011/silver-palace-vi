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
            if (IsInside(gameRoot, output))
                throw new ArgumentException("Output must be outside the game root.");
        }
        catch (Exception error) when (error is ArgumentException or DirectoryNotFoundException or NotSupportedException or PathTooLongException)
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

    private static bool IsInside(string gameRoot, string output)
    {
        var relative = Path.GetRelativePath(gameRoot, output);
        return relative == "." || (!Path.IsPathRooted(relative) &&
            !relative.Equals("..", StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.DirectorySeparatorChar, StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.AltDirectorySeparatorChar, StringComparison.Ordinal));
    }
}
