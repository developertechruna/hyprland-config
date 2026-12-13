-- Configuración moderna nativa de Hyprland (Lua API - Hyprland 0.57.2)
-- Ubicación destino: ~/.config/hypr/hyprland.lua
-- Referencia oficial: https://wiki.hypr.land/Configuring/Start/

------------------
---- MONITORES ----
------------------
-- Detecta automáticamente la resolución y tasa de refresco recomendadas
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = "auto",
})

---------------------
---- VARIABLES DE ENTORNO ----
---------------------
-- Compatibilidad con Wayland, XDG, Toolkits y Cursores
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE", "wayland")
hl.env("XDG_SESSION_DESKTOP", "Hyprland")
hl.env("GDK_BACKEND", "wayland,x11,*")
hl.env("QT_QPA_PLATFORM", "wayland;xcb")
hl.env("CLUTTER_BACKEND", "wayland")
hl.env("SDL_VIDEODRIVER", "wayland")
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
hl.env("XCURSOR_THEME", "catppuccin-mocha-sapphire-cursors")
hl.env("HYPRCURSOR_THEME", "catppuccin-mocha-sapphire-cursors")

-- Compatibilidad Java AWT / Swing (IDEs Java / NetBeans)
hl.env("_JAVA_AWT_WM_NONREPARENTING", "1")

-- Servidor MPD local (Cantata / mpc)
hl.env("MPD_HOST", "127.0.0.1")
hl.env("MPD_PORT", "6600")

-------------------
---- AUTOSTART ----
-------------------
hl.on("hyprland.start", function()
    -- Sincronización de entorno para D-Bus y Portales XDG
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP PATH")
    hl.exec_cmd("systemctl --user restart xdg-desktop-portal.service")

    -- Componentes principales de la interfaz
    hl.exec_cmd("waybar")                                            -- Barra superior (Waybar)
    hl.exec_cmd("swaync")                                            -- Centro de notificaciones
    hl.exec_cmd("awww-daemon")                                       -- Servidor de fondos de pantalla
    hl.exec_cmd("bash ~/.config/hypr/wallpaper_loop.sh")             -- Rotación de fondos
    hl.exec_cmd("nm-applet --indicator")                               -- Bandeja de red / VPN
    hl.exec_cmd("blueman-applet")                                    -- Bandeja de Bluetooth
    hl.exec_cmd("hypridle")                                          -- Administrador de inactividad

    -- Historial del portapapeles
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- Agente de autenticación Polkit
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")

    -- Scripts de experiencia de usuario y temas
    hl.exec_cmd("~/.config/hypr/drag_edge.py")
    hl.exec_cmd("python3 ~/.config/hypr/launch_docks.py")
    hl.exec_cmd("bash ~/.config/hypr/set_gtk.sh")
    hl.exec_cmd("bash ~/.config/hypr/power_notify.sh")

    -- Dynamic Island interactiva (HyprPerch)
    hl.exec_cmd("~/.local/bin/hyprperch")

    -- Inhibir apagado directo por botón físico para pedir confirmación con Rofi
    hl.exec_cmd("systemd-inhibit --what=handle-power-key --who='Hyprland' --why='Confirmar apagado con Rofi' --mode=block sleep infinity")

    -- Lanzador de aplicaciones residente (latencia cero)
    -- hl.exec_cmd("hyprlauncher -d")

    -- Carga de plugins gestionados por hyprpm (HyprCapture)
    hl.exec_cmd("hyprpm reload -n")
end)

-- Permiso para que hyprpm cargue plugins (sistema de permisos de Hyprland)
hl.permission("/usr/(bin|local/bin)/hyprpm", "plugin", "allow")

-----------------------
---- CONFIGURACIÓN GENERAL Y ESTILO ----
-----------------------
hl.config({
    ecosystem = {
        no_update_news = true,
        no_donation_nag = true,
    },

    misc = {
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        force_default_wallpaper = 0,
        mouse_move_focuses_monitor = true,
    },

    cursor = {
        no_hardware_cursors = true,
        sync_gsettings_theme = true,
        enable_hyprcursor = true,
    },

    input = {
        kb_layout = "us,latam",
        follow_mouse = 1,
        touchpad = {
            natural_scroll = true,
        },
        sensitivity = 0,
    },

    general = {
        gaps_in = 2,
        gaps_out = 2,
        border_size = 2,

        col = {
            active_border = { colors = { "rgb(74c7ec)", "rgb(89b4fa)" }, angle = 45 },
            inactive_border = "rgba(313244aa)",
        },

        layout = "dwindle",
        resize_on_border = false,
        allow_tearing = false,
    },

    decoration = {
        rounding = 6,
        rounding_power = 2.0,
        active_opacity = 0.98,
        inactive_opacity = 0.90,

        blur = {
            enabled = true,
            size = 6,
            passes = 2,
            new_optimizations = true,
            ignore_opacity = true,
            xray = false,
        },

        shadow = {
            enabled = true,
            range = 15,
            render_power = 3,
            color = "rgba(11111b88)",
        },
    },

    animations = {
        enabled = true,
    },

    dwindle = {
        preserve_split = true,
    },
})

---------------------
---- ANIMACIONES ----
---------------------
hl.curve("myBezier",   { type = "bezier", points = { {0.05, 0.9}, {0.1, 1.05} } })
hl.curve("realsmooth", { type = "bezier", points = { {0.28, 0.0}, {0.0,  0.99} } })
hl.animation({ leaf = "windows",     enabled = true, speed = 4, bezier = "myBezier" })
hl.animation({ leaf = "windowsOut",  enabled = true, speed = 4, bezier = "default", style = "popin 80%" })
hl.animation({ leaf = "border",      enabled = true, speed = 5, bezier = "default" })
hl.animation({ leaf = "borderangle", enabled = true, speed = 4, bezier = "default" })
hl.animation({ leaf = "fade",        enabled = true, speed = 4, bezier = "default" })
hl.animation({ leaf = "workspaces",  enabled = true, speed = 3, bezier = "default" })

-----------------------
---- ATAJOS DE TECLADO ----
-----------------------
local mainMod = "SUPER"

-- Cambio de distribución de teclado y actualización de mayúsculas
hl.bind(mainMod .. " + SPACE", hl.dsp.exec_cmd("python3 ~/.config/hypr/switch_layout.py"))
hl.bind("Caps_Lock",          hl.dsp.exec_cmd("pkill -RTMIN+1 waybar"))

-- Lanzadores de aplicaciones
hl.bind(mainMod .. " + RETURN",   hl.dsp.exec_cmd("which kitty >/dev/null 2>&1 && kitty || xfce4-terminal"))
hl.bind(mainMod .. " + B",        hl.dsp.exec_cmd("firefox"))
hl.bind(mainMod .. " + E",        hl.dsp.exec_cmd("thunar"))
hl.bind(mainMod .. " + D",        hl.dsp.exec_cmd("rofi -show drun"))
hl.bind(mainMod .. " + SHIFT + D", hl.dsp.exec_cmd("nwg-drawer"))
hl.bind(mainMod .. " + M",        hl.dsp.exec_cmd("nwg-drawer"))
hl.bind(mainMod .. " + A",        hl.dsp.exec_cmd("python3 ~/.config/hypr/toggle_dock.py"))
hl.bind(mainMod .. " + I",        hl.dsp.exec_cmd("~/.local/bin/hyprperch toggle"))
hl.bind(mainMod .. " + Escape",   hl.dsp.exec_cmd("wlogout"))
hl.bind(mainMod .. " + P",        hl.dsp.exec_cmd("cliphist list | rofi -dmenu | cliphist decode | wl-copy"))
hl.bind(mainMod .. " + N",        hl.dsp.exec_cmd("swaync-client -t -sw"))
hl.bind(mainMod .. " + SHIFT + N", hl.dsp.exec_cmd("swaync-client -d -sw"))

-- Control de Ventanas y Sistema
hl.bind(mainMod .. " + Q",         hl.dsp.window.close())
hl.bind(mainMod .. " + SHIFT + K", hl.dsp.exec_cmd("hyprctl kill"))
hl.bind(mainMod .. " + SHIFT + E", hl.dsp.exit())
hl.bind(mainMod .. " + V",         hl.dsp.window.float({ action = "toggle" }))
hl.bind("ALT + Tab",               hl.dsp.exec_cmd("rofi -show window"))
hl.bind(mainMod .. " + F",         hl.dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" }))
hl.bind(mainMod .. " + SHIFT + L", hl.dsp.exec_cmd("hyprlock"))

-- Capturas de pantalla con Hyprland / Wayland (Grim, Slurp, Swappy / Satty)
hl.bind(mainMod .. " + S",         hl.dsp.exec_cmd("~/.config/hypr/screenshot.sh edit"))
hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd("~/.config/hypr/screenshot.sh copy"))
hl.bind(mainMod .. " + ALT + S",   hl.dsp.exec_cmd("~/.config/hypr/screenshot.sh full"))
hl.bind(mainMod .. " + CTRL + S",  hl.dsp.exec_cmd("~/.config/hypr/screenshot.sh window"))

-- Foco entre ventanas (estilo Vim: H, J, K, L)
hl.bind(mainMod .. " + H", hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + L", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + K", hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + J", hl.dsp.focus({ direction = "down" }))

-- Workspaces 1 al 10 (Foco y Movimiento)
for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,             hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key,     hl.dsp.window.move({ workspace = i }))
end

-- Navegación relativa entre workspaces
hl.bind(mainMod .. " + left",          hl.dsp.focus({ workspace = "r-1" }))
hl.bind(mainMod .. " + right",         hl.dsp.focus({ workspace = "r+1" }))
hl.bind(mainMod .. " + SHIFT + left",  hl.dsp.window.move({ workspace = "r-1" }))
hl.bind(mainMod .. " + SHIFT + right", hl.dsp.window.move({ workspace = "r+1" }))
hl.bind(mainMod .. " + SHIFT + down",  hl.dsp.window.move({ direction = "down" }))

-- Mover y redimensionar ventanas con el ratón
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Controles multimedia (Volumen y Brillo)
hl.bind("XF86AudioRaiseVolume",  hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+"), { repeating = true })
hl.bind("XF86AudioLowerVolume",  hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { repeating = true })
hl.bind("XF86AudioMute",         hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true })
hl.bind("XF86AudioMicMute",      hl.dsp.exec_cmd("bash ~/.config/hypr/toggle_mic.sh"),          { locked = true })
hl.bind(mainMod .. " + SHIFT + M", hl.dsp.exec_cmd("bash ~/.config/hypr/toggle_mic.sh"))
hl.bind("XF86MonBrightnessUp",   hl.dsp.exec_cmd("brightnessctl set 5%+"),                      { repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl set 5%-"),                      { repeating = true })

-- Control de reproducción multimedia
hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause || mpc toggle"), { locked = true })
hl.bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl next || mpc next"),         { locked = true })
hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous || mpc prev"),     { locked = true })

-- Botón físico de apagado: pedir confirmación con Rofi en lugar de apagar directamente
hl.bind("XF86PowerOff", hl.dsp.exec_cmd("bash ~/.config/rofi/confirm.sh poweroff"))

-- Vista general de ventanas estilo Mission Control (Hymission, plugin nativo vía hyprpm)
if hl.plugin.hymission then
    hl.config({
        plugin = {
            hymission = {
                toggle_switch_mode        = 1,
                switch_toggle_auto_next   = 1,
                switch_release_key        = "Super_L",
                overview_focus_follows_mouse = 1,
                selected_expand_scale     = 1.12,
                show_focus_indicator      = 1,
                close_button_enabled      = 1,
                workspace_strip_anchor    = "left",
                hide_bar_when_strip       = 1,
                backdrop_blur             = 1,
                backdrop_color            = "rgba(11111b99)",
                focus_hover_color         = "rgba(89b4fa8c)",
                focus_selected_color      = "rgba(74c7ecf2)",
                stage_enabled             = 0,
            },
        },
    })
    hl.bind(mainMod .. " + Tab",          hl.plugin.hymission.toggle)
    hl.bind(mainMod .. " + SHIFT + Tab",  function() hl.plugin.hymission.toggle("reverse") end)
    hl.bind(mainMod .. " + CTRL + Tab",   function() hl.plugin.hymission.toggle("forceall") end)
    hl.bind(mainMod .. " + comma",        function() hl.plugin.hymission.stage_toggle() end)

    hl.plugin.hymission.gesture({ fingers = 3, direction = "vertical",   action = "toggle" })
    hl.plugin.hymission.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
else
    -- Gestos nativos de touchpad para cambiar de workspace cuando no hay overview
    hl.gesture({
        fingers = 3,
        direction = "horizontal",
        action = "workspace",
    })
end

-- Efecto de resalte suave al recibir foco (hyprfocus)
if hl.plugin.hyprfocus then
    hl.config({
        plugin = {
            hyprfocus = {
                enabled = true,
                animate_floating = true,
                animate_workspacechange = true,
                keyboard_focus_animation = "flash",
                mouse_focus_animation = "flash",
                flash = {
                    flash_opacity = 0.80,
                    in_bezier = "realsmooth",
                    in_speed = 0.5,
                    out_bezier = "realsmooth",
                    out_speed = 3,
                },
                shrink = {
                    shrink_percentage = 0.95,
                    in_bezier = "realsmooth",
                    in_speed = 0.5,
                    out_bezier = "realsmooth",
                    out_speed = 3,
                },
            },
        },
    })
end

-- Doble borde estilizado para ventanas (borders-plus-plus)
if hl.plugin["borders-plus-plus"] then
    hl.config({
        plugin = {
            ["borders-plus-plus"] = {
                add_borders = 1,
                ["col.border_1"] = "rgb(181825)",
                border_size_1 = 2,
                natural_rounding = "yes",
            },
        },
    })
end

---------------------------------
---- REGLAS DE VENTANA Y CAPA ----
---------------------------------
-- Reglas generales de estabilidad
hl.window_rule({
    name = "suppress-maximize",
    match = { class = ".*" },
    suppress_event = "maximize",
})

hl.window_rule({
    name = "fix-xwayland-drags",
    match = {
        class = "^$",
        title = "^$",
        xwayland = true,
        float = true,
        fullscreen = false,
        pin = false,
    },
    no_focus = true,
})

-- Abrir cada ventana nueva (no flotante ni modal) en un espacio de trabajo vacío del monitor actual
-- Debe ir ANTES de las reglas flotantes para que éstas puedan anularla con workspace = "unset"
hl.window_rule({
    name = "new-window-empty-workspace",
    match = { float = false, modal = false },
    workspace = "emptym",
})

-- ---------------------------------------------------------------------
-- Grupo A: Modales, Portales, Autenticación y Diálogos del Sistema
-- ---------------------------------------------------------------------
hl.window_rule({
    name = "modal-dialogs",
    match = { modal = true },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "xdg-portals-and-pickers",
    match = { class = "^(xdg-desktop-portal-gtk|xdg-desktop-portal-hyprland|xdg-desktop-portal-kde|hyprland-share-picker)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "auth-agents",
    match = { class = "^(polkit-gnome-authentication-agent-1|gcr-prompter|gcr-viewer|org\\.gnupg\\.pinentry.*|pinentry.*)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "script-dialogs",
    match = { class = "^(zenity|org\\.gnome\\.Zenity|yad|kdialog)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "generic-file-dialogs",
    match = { title = "^(Open File|Open Files|Open Folder|Save File|Save As|Save Image|Choose Files|Select File|Select Folder|File Upload|Enter name of file to save to.*|Abrir archivo|Abrir carpeta|Guardar archivo|Guardar como|Seleccionar archivo|Seleccionar carpeta|Subir archivo)$" },
    float = true,
    center = true,
    workspace = "unset",
})

-- ---------------------------------------------------------------------
-- Grupo B: IDEs y Herramientas de Desarrollo
-- ---------------------------------------------------------------------
hl.window_rule({
    name = "eclipse-dialogs",
    match = {
        class = "^([Ee]clipse)$",
        title = "^(.*)(Dialog|Properties|Preferences|Wizard|Settings|New|Open|Save|Select|Progress|Confirm|Find|Search|Replace|Refactor|Rename|Git|Commit|Push|Pull|Merge|Update|Error|Warning|Information|Attention|Question|Delete|Create|Export|Import|Install|Launch|Debug).*$",
    },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "eclipse-select",
    match = { class = "^([Ee]clipse)$", title = "^(Select).*$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "eclipse-progress",
    match = { class = "^([Ee]clipse)$", title = "^(Progress).*$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "eclipse-confirm",
    match = { class = "^([Ee]clipse)$", title = "^(Confirm).*$" },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "ide-url-handlers",
    match = { class = "^(code-url-handler|code-oss-url-handler|cursor-url-handler|antigravity-ide-url-handler)$" },
    float = true,
    workspace = "unset",
})
hl.window_rule({
    name = "vscode-like-dialogs",
    match = {
        class = "^(antigravity-ide|code-oss|code|cursor)$",
        title = "^(Open Folder|Open File|Open Workspace|Save As|Save File|Confirm|Preferences|Settings|Select .*)$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "dbeaver-dialogs",
    match = {
        class = "^([Dd][Bb]eaver)$",
        title = "^(.*)(Connection|Driver|Preferences|Properties|Export|Import|Confirm|Delete|Rename|Edit|New|Open|Save|Error|Warning|Progress|Filter|Find|Replace|About|Update|Certificate|Password|Authentication).*$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

-- ---------------------------------------------------------------------
-- Grupo C: Gestor de Archivos, Mensajería, Navegadores y Ofimática
-- ---------------------------------------------------------------------
hl.window_rule({
    name = "thunar-dialogs",
    match = {
        class = "^([Tt]hunar)$",
        title = "negative:^(.+ - Thunar|[Tt]hunar)$",
    },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "thunar-tools",
    match = { class = "^(thunar-settings|thunar-volman-settings)$" },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "zapzap-dialogs",
    match = {
        class = "^(com\\.rtosta\\.zapzap)$",
        title = "negative:^(ZapZap)$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "thunderbird-dialogs",
    match = {
        class = "^(thunderbird|org\\.mozilla\\.Thunderbird)$",
        title = "^(Write:|Redactar:|Calendar Reminders|Recordatorios|About Mozilla Thunderbird|Password Required|Confirm|Delete|Attach|Adjuntar).*$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "picture-in-picture",
    match = { title = "^(.*)(Picture-in-Picture|Picture-in-picture|Picture in picture|Imagen en imagen)(.*)$" },
    float = true,
    pin = true,
    size = "450 255",
    workspace = "unset",
})
hl.window_rule({
    name = "firefox-popups",
    match = {
        class = "^(firefox|librewolf)$",
        title = "^(Library|About Mozilla Firefox|Page Info|Extension:.*)$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "libreoffice-dialogs",
    match = {
        class = "^(soffice|libreoffice.*)$",
        title = "^(.*)(Open|Abrir|Save|Guardar|Confirm|Properties|Choose|Select|Seleccionar|Warning|Error|Attention|Delete|Replace|Print|Imprimir|Export|Exportar|PDF Options|Password|Contraseña|Recovery|Recuperación|Text Import|Importación de texto).*$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

hl.window_rule({
    name = "cantata-dialogs",
    match = {
        class = "^(.*[Cc]antata.*)$",
        title = "^(.*)(Preferences|Preferencias|Settings|Configuración|Initial Settings|Properties|Propiedades).*$",
    },
    float = true,
    center = true,
    workspace = "unset",
})

-- ---------------------------------------------------------------------
-- Grupo D: Utilidades Compactas del Sistema (siempre flotantes en workspace actual)
-- ---------------------------------------------------------------------
hl.window_rule({ match = { class = "^(org\\.pulseaudio\\.pavucontrol)$" }, float = true, center = true, workspace = "unset" })
hl.window_rule({ match = { class = "^(nm-connection-editor)$" },         float = true, center = true, workspace = "unset" })
hl.window_rule({ match = { class = "^(nm-applet)$" },                     float = true, center = true, workspace = "unset" })
hl.window_rule({ match = { class = "^(blueman-.*)$" },                    float = true, center = true, workspace = "unset" })

hl.window_rule({
    name = "nm-openconnect",
    match = { class = "^(nm-openconnect-auth-dialog)$" },
    float = true,
    center = true,
    size = "550 450",
    workspace = "unset",
})
hl.window_rule({
    name = "stoken-gui",
    match = { class = "^(stoken-gui)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "floating-terminal",
    match = { class = "^(floating_terminal)$" },
    float = true,
    center = true,
    size = "750 500",
    workspace = "unset",
})
hl.window_rule({
    name = "xfce4-terminal-prefs",
    match = {
        class = "^(xfce4-terminal)$",
        title = "^(Terminal Preferences|Preferencias de la terminal|Preferences|Preferencias)$",
    },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "xfce4-about",
    match = { class = "^(xfce4-about)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "xfce4-appfinder",
    match = { class = "^(xfce4-appfinder)$" },
    float = true,
    center = true,
    size = "800 500",
    workspace = "unset",
})
hl.window_rule({
    name = "appfinder-title",
    match = { title = "^(Application Finder)$" },
    float = true,
    center = true,
    size = "800 500",
    workspace = "unset",
})
hl.window_rule({
    name = "system-config-printer",
    match = { class = "^(system-config-printer|scp-dbus-service\\.py)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "vokoscreen",
    match = { class = "^([Vv]okoscreen.*)$" },
    float = true,
    center = true,
    size = "500 700",
    workspace = "unset",
})
hl.window_rule({
    name = "kooha",
    match = { class = "^(io\\.github\\.seadve\\.Kooha|kooha)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "flameshot",
    match = { class = "^(flameshot|org\\.flameshot\\.Flameshot)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "swappy",
    match = { class = "^(swappy)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "satty",
    match = { class = "^(com\\.gabm\\.satty)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "trayscale",
    match = { class = "^(dev\\.deedles\\.Trayscale)$" },
    float = true,
    center = true,
    size = "480 600",
    workspace = "unset",
})
hl.window_rule({
    name = "xarchiver",
    match = { class = "^([Xx]archiver)$" },
    float = true,
    center = true,
    workspace = "unset",
})
hl.window_rule({
    name = "image-roll",
    match = { class = "^(image-roll|com\\.github\\.weclaw1\\.ImageRoll)$" },
    float = true,
    center = true,
    size = "1000 700",
    workspace = "unset",
})
hl.window_rule({
    name = "gigolo",
    match = { class = "^(gigolo)$" },
    float = true,
    center = true,
    size = "700 450",
    workspace = "unset",
})
hl.window_rule({
    name = "catfish",
    match = { class = "^(catfish|org\\.xfce\\.Catfish)$" },
    float = true,
    center = true,
    size = "800 550",
    workspace = "unset",
})

-- ---------------------------------------------------------------------
-- Grupo E: Estética de Terminales (se mantienen en nuevo workspace vacío)
-- ---------------------------------------------------------------------
hl.window_rule({
    name = "terminal-opacity-xfce",
    match = { class = "^(xfce4-terminal)$" },
    opacity = "0.94 0.88",
})
hl.window_rule({
    name = "terminal-opacity-kitty",
    match = { class = "^(kitty)$" },
    opacity = "0.94 0.88",
})

-- Reglas de capas (Layer Rules para Waybar, Rofi, hyprlauncher y SwayNC)
hl.layer_rule({
    name = "waybar-blur",
    match = { namespace = "^(waybar)$" },
    blur = true,
})
hl.layer_rule({
    name = "rofi-blur",
    match = { namespace = "^(rofi)$" },
    blur = true,
    ignore_alpha = 0.5,
})
hl.layer_rule({
    name = "hyprlauncher-blur",
    match = { namespace = "^(hyprlauncher)$" },
    blur = true,
    ignore_alpha = 0.5,
})
hl.layer_rule({
    name = "swaync-blur",
    match = { namespace = "^(swaync.*)$" },
    blur = true,
    ignore_alpha = 0.5,
})
hl.layer_rule({
    name = "hyprperch-noanim",
    match = { namespace = "^(hyprperch)$" },
    no_anim = true,
})
hl.layer_rule({
    name = "nwg-dock-blur",
    match = { namespace = "^(nwg-dock)$" },
    blur = true,
    ignore_alpha = 0.45,
})
