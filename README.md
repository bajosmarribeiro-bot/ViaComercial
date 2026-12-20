# ViaComercial

## Ícone ao instalar como app (PWA)

No Streamlit Community Cloud (`viacomercial.streamlit.app`), o diálogo de instalação do navegador ("Instalar app") costuma manter o nome "Streamlit" e o ícone padrão da plataforma, mesmo com `page_icon` e os ícones em `assets/` (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`) configurados corretamente — é uma limitação do host, que não expõe um `manifest.webmanifest` customizável.

Para ter nome e ícone próprios nesse diálogo de instalação, é necessário colocar a aplicação atrás de um proxy reverso (ex.: Cloudflare Worker ou Nginx) que sirva um `manifest.webmanifest` próprio apontando para os ícones acima.
