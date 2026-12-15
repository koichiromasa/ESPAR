import java.io.*;
import java.util.Map;
import javax.vecmath.Point3f;
import org.jmol.adapter.smarter.SmarterJmolAdapter;
import org.jmol.api.JmolViewer;
import org.jmol.viewer.JmolConstants;

/** Headless Jmol adapter. All filenames are fixed in a private working directory. */
public final class Bridge {
    private final JmolViewer viewer = JmolViewer.allocateViewer(null, new SmarterJmolAdapter());

    private void run(String command) throws IOException {
        viewer.scriptWait(command);
        if (viewer.getErrorMessage() != null) throw new IOException(viewer.getErrorMessage());
    }

    private void mesh(String file) throws IOException {
        Map<?,?> m = (Map<?,?>) viewer.getProperty(null, "isosurfaceInfo", null);
        int n = (int)m.get("vertexCount");
        int t = (int)m.get("polygonCount");
        Point3f[] points = (Point3f[])m.get("vertices");
        float[] values = (float[])m.get("vertexValues");
        int[][] faces = (int[][])m.get("polygons");
        try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(file)))) {
            out.writeInt(n);
            out.writeInt(t);
            for (int i=0; i<n; i++) {
                out.writeFloat(points[i].x);
                out.writeFloat(points[i].y);
                out.writeFloat(points[i].z);
                out.writeFloat(values == null ? 0 : values[i]);
            }
            for (int i=0; i<t; i++)
                for (int j=0; j<3; j++) out.writeInt(faces[i][j]);
        }
    }

    private void render(DataOutputStream out) throws Exception {
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, "US-ASCII"));
        String previous = "";
        int style = 0, transparency = 0;
        for (String line; (line=input.readLine())!=null;) {
            String[] part = line.split(" ");
            int slot = Integer.parseInt(part[0]);
            int width = Integer.parseInt(part[1]);
            // Square exports omit the optional preview height.
            int height = part.length == 13 ? Integer.parseInt(part[12]) : width;
            if (slot < 0 || slot > 2 || width < 64 || width > 8192 || height < 64 || height > 8192)
                throw new IOException("Invalid frame");
            int nextStyle = Integer.parseInt(part[10]);
            int level = Integer.parseInt(part[11]);
            if (nextStyle < 0 || nextStyle > 2 || level < 0 || level > 8)
                throw new IOException("Invalid structure or transparency");
            if (style != nextStyle) {
                if (style == 0 || nextStyle == 0) {
                    run(nextStyle == 0 ? "zap" : "load \"CUBE::atoms.cube\"; color atoms cpk");
                    previous = "";
                }
                if (nextStyle == 1) run("spacefill 0.15; wireframe 0.15");
                if (nextStyle == 2) run("spacefill 20%; wireframe 0.13");
                style = nextStyle;
            }
            if (!previous.equals(part[0])) {
                run("isosurface delete; isosurface \"map"+slot+".jvxl\"; background white; frank off; set perspectiveDepth false");
                previous = part[0];
                transparency = 0;
            }
            if (transparency != level) {
                if (transparency == 8) run("isosurface on");
                if (level == 8) run("isosurface off");
                else if (level == 0) run("color isosurface opaque");
                else run("color isosurface translucent " + (level / 8.0));
                transparency = level;
            }
            viewer.setScreenDimension(width, height);
            // Use the short side to preserve the zoom and reveal the extra space.
            if (width != height) run("set zoomLarge false");
            StringBuilder s = new StringBuilder("reset; center {");
            for (int j=2; j<=4; j++) s.append(Double.parseDouble(part[j])).append(" ");
            s.append("}; set rotationRadius ").append(Double.parseDouble(part[5]));
            for (int j=6; j<=8; j++) s.append("; rotate ").append("xyz".charAt(j-6)).append(" ").append(Double.parseDouble(part[j]));
            s.append("; zoom ").append(Double.parseDouble(part[9]));
            run(s.toString());
            byte[] png = (byte[])viewer.getImageAs("PNG", -1, width, height, null, null);
            out.writeInt(png.length);
            out.write(png);
            out.flush();
        }
    }

    public static void main(String[] args) throws Exception {
        DataOutputStream out = new DataOutputStream(System.out);
        System.setOut(System.err);
        Bridge app = new Bridge();
        app.viewer.setScreenDimension(512, 512);
        switch (args[0]) {
            case "surface":
                app.run("load \"CUBE::atoms.cube\"; isosurface vdW; write isosurface \"surface.jvxl\"");
                app.mesh("surface.bin");
                break;
            case "read":
                for (int i=0; i<Integer.parseInt(args[1]); i++) {
                    app.run("isosurface delete; isosurface \"map"+i+".jvxl\"");
                    app.mesh("map"+i+".bin");
                }
                break;
            case "palette":
                for (int[] colors: new int[][]{JmolConstants.argbsRoygbScale, JmolConstants.argbsRwbScale}) {
                    for (int c: colors) out.writeInt(c);
                    out.writeInt(0);
                }
                break;
            case "render": app.render(out); break;
            default: throw new IllegalArgumentException();
        }
        System.exit(0);
    }
}
