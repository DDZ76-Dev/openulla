// Headless helper: find byte patterns, follow references, decompile functions.
// Args: <out.txt> then any of
//   pat:<hex>        search all memory for the bytes; report refs to each hit
//   fn:<hexaddr>     decompile the function containing this address
//   callers:<hexaddr> list call sites of the function at this address
//   depth:<n>        also decompile callees of reported functions to depth n (default 0)
// @category ULLA
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.mem.*;
import java.io.*;
import java.util.*;

public class XrefDecomp extends GhidraScript {
    private PrintWriter out;
    private DecompInterface dec;
    private final Set<Address> done = new HashSet<>();

    private void decompile(Function f, int depth) throws Exception {
        if (f == null || done.contains(f.getEntryPoint())) return;
        done.add(f.getEntryPoint());
        DecompileResults r = dec.decompileFunction(f, 120, monitor);
        out.println("\n===== FUNCTION " + f.getName() + " @ " + f.getEntryPoint());
        out.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// decompile failed: " + r.getErrorMessage());
        if (depth > 0) for (Function c : f.getCalledFunctions(monitor)) decompile(c, depth - 1);
    }

    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        out = new PrintWriter(new FileWriter(a[0], true));
        dec = new DecompInterface();
        dec.openProgram(currentProgram);
        int depth = 0;
        for (int i = 1; i < a.length; i++) if (a[i].startsWith("depth:")) depth = Integer.parseInt(a[i].substring(6));
        out.println("##### " + currentProgram.getName());
        Memory mem = currentProgram.getMemory();
        for (int i = 1; i < a.length; i++) {
            String s = a[i];
            if (s.startsWith("pat:")) {
                byte[] pat = hex(s.substring(4));
                Address p = mem.getMinAddress();
                while (p != null && (p = mem.findBytes(p, pat, null, true, monitor)) != null) {
                    out.println("\n## pattern " + s.substring(4) + " at " + p);
                    for (Reference ref : getReferencesTo(p)) {
                        Function f = getFunctionContaining(ref.getFromAddress());
                        out.println("   ref from " + ref.getFromAddress() + " (" + ref.getReferenceType() + ") in " + (f == null ? "?" : f.getName()));
                        decompile(f, depth);
                    }
                    p = p.add(1);
                }
            } else if (s.startsWith("fn:")) {
                Address ad = toAddr(Long.parseLong(s.substring(3), 16));
                Function f = getFunctionContaining(ad);
                if (f == null) { createFunction(ad, null); f = getFunctionAt(ad); }
                decompile(f, depth);
            } else if (s.startsWith("callers:")) {
                Address ad = toAddr(Long.parseLong(s.substring(8), 16));
                out.println("\n## callers of " + ad);
                for (Reference ref : getReferencesTo(ad)) {
                    Function f = getFunctionContaining(ref.getFromAddress());
                    out.println("   " + ref.getFromAddress() + " " + ref.getReferenceType() + " in " + (f == null ? "?" : f.getName() + " @ " + f.getEntryPoint()));
                }
            }
        }
        out.close();
    }

    private static byte[] hex(String h) {
        byte[] b = new byte[h.length() / 2];
        for (int i = 0; i < b.length; i++) b[i] = (byte) Integer.parseInt(h.substring(2 * i, 2 * i + 2), 16);
        return b;
    }
}
