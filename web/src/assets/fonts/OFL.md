# Font licences

Every font in this folder is from Google Fonts and licensed under the SIL Open Font License 1.1
(https://openfontlicense.org): Fraunces, Inter, Playfair Display, Karla, DM Serif Display, DM Sans,
Oswald, Space Grotesk, Cormorant Garamond, Manrope, JetBrains Mono. Latin subset, woff2,
committed so builds never depend on a network fetch (next/font/local self-hosts them exactly
as next/font/google would).

`web/public/fonts` (the rest of "Choose your own", lib/fonts.ts) has the same source and licence:
Lora, Tiro Devanagari Hindi, Poppins, Hind, Nunito, Quicksand, Baloo 2, Mukta, Bebas Neue, Anton,
Caveat, Kalam. Each file is Google's Latin subset plus the rupee sign; `-devanagari` files hold the
Hindi letters. `preview/` has every font's name only, for the picker.
