{
  description = "Courses flowchart";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      forAllSystems =
        f:
        nixpkgs.lib.genAttrs nixpkgs.lib.systems.flakeExposed (system: f nixpkgs.legacyPackages.${system});

      font = pkgs: pkgs.iosevka-bin.override { variant = "CurlySlab"; };

      tools = pkgs: [
        pkgs.gnumake
        pkgs.graphviz
        pkgs.python3
      ];

      fontsConf =
        pkgs:
        pkgs.makeFontsConf {
          fontDirectories = [
            (font pkgs)
            pkgs.liberation_ttf
          ];
        };
    in
    {
      packages = forAllSystems (pkgs: {
        default = pkgs.stdenvNoCC.mkDerivation {
          pname = "courses-flowchart";
          version = self.shortRev or self.dirtyShortRev or "unknown";
          src = self;

          nativeBuildInputs = tools pkgs;

          FONTCONFIG_FILE = fontsConf pkgs;

          doCheck = true;

          preBuild = ''
            export HOME=$TMPDIR
          '';

          checkPhase = ''
            runHook preCheck
            make test check-layout
            runHook postCheck
          '';

          installPhase = ''
            runHook preInstall
            install -Dm644 -t $out build/*.svg build/*.pdf build/*.json
            runHook postInstall
          '';
        };
      });

      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShellNoCC {
          packages = tools pkgs;
          FONTCONFIG_FILE = fontsConf pkgs;
          PYTHONPATH = "src";
        };
      });

      formatter = forAllSystems (pkgs: pkgs.nixfmt-tree);
    };
}
