# Drift Nave

Projeto openFrameworks do jogo Drift Nave.

## Como abrir em outro computador

Este repositório é a própria pasta do app openFrameworks. Ao clonar, coloque a pasta dentro de uma instalação do openFrameworks:

```text
openFrameworks/
  apps/
    myApps/
      drift_nave/   <- clone este repositório aqui
```

Exemplo:

```powershell
cd C:\Users\SEU_USUARIO\openFrameworks\apps\myApps
git clone https://github.com/raphaelminhoso/drift_nave.git drift_nave
cd drift_nave
```

O projeto usa o layout padrão do openFrameworks com:

- `src/` para o código C++
- `bin/data/` para assets
- `addons.make` para addons
- `Makefile` e `config.make` apontando para `OF_ROOT = ../../..`

Por isso a pasta precisa estar em `openFrameworks/apps/myApps/drift_nave` ou outro caminho equivalente com três níveis até a raiz do openFrameworks.

## Compilar no Windows MSYS2

Use o terminal MSYS2/MinGW64 da instalação do openFrameworks:

```bash
cd /c/Users/SEU_USUARIO/openFrameworks/apps/myApps/drift_nave
make -j4
```

Depois rode:

```bash
cd bin
./drift_nave.exe
```

Se o executável sair com outro nome, use o `.exe` gerado dentro de `bin/`.

## Usar o sensor OAK

Instale as dependências Python:

```powershell
python -m pip install -r tools\requirements_oak_hand.txt
```

Rode o tracker com preview:

```powershell
python tools\oak_hand_tracker.py --preview
```

O jogo escuta o tracker via UDP na porta `5055`. Se o eixo X ficar invertido:

```powershell
python tools\oak_hand_tracker.py --preview --no-mirror
```

## Visual Studio / Project Generator

Esta cópia foi desenvolvida na versão `of_v0.12.1_msys2_mingw64_release`, que usa `Makefile`. Essa instalação não inclui arquivos `.sln/.vcxproj`.

Se você estiver usando uma versão do openFrameworks com Visual Studio/Project Generator, gere os arquivos de projeto no outro computador apontando para esta pasta `drift_nave`. Não é necessário recriar `src/` nem `bin/data/`; eles já estão neste repositório.
