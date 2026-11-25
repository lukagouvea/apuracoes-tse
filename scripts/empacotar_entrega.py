"""Monta o .zip de entrega do trabalho: código (commit atual), dados processados e artigo.

Uso:
    python3 scripts/empacotar_entrega.py [--dados RAIZ_TSE] [--artigo artigo.pdf]
                                         [--link-dados URL] [--saida entrega/arquivo.zip]

Estrutura do .zip:
    LEIAME.md            instruções de execução para quem for corrigir
    artigo.pdf           (se --artigo for informado)
    codigo/              `git archive` do HEAD: notebook, src/, configs/, reports/ ...
    dados/processed/     apenas o que o notebook lê nos modos `resultados` e `replays`
    dados/manifests/     procedência (URL e SHA-256) de cada arquivo baixado do TSE
    dados/MANIFESTO.json tamanho e SHA-256 de cada arquivo de dados

Ficam de fora os brutos do TSE (cerca de 3,6 GB, refeitos com PREPARAR_DADOS=1), os
`votes.parquet` intermediários e as pastas de ordem antigas (`first-totalization-order-*`).
Usa só a biblioteca padrão, para rodar fora do contêiner.
"""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import zipfile
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EXCLUIR_ARQUIVOS = {'votes.parquet'}
EXCLUIR_PASTAS = ('first-totalization-order-',)

LEIAME = """# INF425 — Projeção do segundo turno a partir de apurações parciais

Conteúdo:

- `artigo.pdf`: artigo{artigo_nota}.
- `codigo/notebooks/experimento.ipynb`: notebook único do experimento, com as saídas da última execução.
- `codigo/`: pacote `projecao` (`src/`), configurações, scripts, testes e resultados versionados (`reports/`).
  O notebook importa o pacote de `codigo/src`, por isso deve ser aberto dentro de `codigo/`.
- `dados/processed/`: dados do TSE já preparados (seções do 2º turno, referência do 1º turno,
  ordem de recebimento dos BUs e as 32 disputas de governador), suficientes para executar o notebook.
  `dados/manifests/` traz a URL e o SHA-256 de cada arquivo original do TSE.
  `dados/MANIFESTO.json` lista o tamanho e o SHA-256 de cada arquivo.
- Dados brutos do TSE (cerca de 3,6 GB): {link_bruto}

Commit do código: `{commit}` · pacote gerado em {hoje}.

## Executar o notebook

Com Docker (Python 3.12 e as versões fixadas do experimento):

```bash
cd codigo
TSE_DATA_ROOT=../dados ./scripts/cpu.sh build
TSE_DATA_ROOT=../dados ./scripts/cpu.sh -m jupyter nbconvert --to notebook --execute --inplace notebooks/experimento.ipynb
```

Sem Docker, em Python 3.12:

```bash
cd codigo
pip install -r requirements-reproduce.txt -r requirements-torch-cpu.txt -r notebooks/requirements.txt
TSE_DATA_ROOT=../dados jupyter nbconvert --to notebook --execute --inplace notebooks/experimento.ipynb
```

O modo padrão (`MODO_EXECUCAO=resultados`) leva poucos minutos: recalcula a análise exploratória,
o boosting e as figuras e confere tudo com os resultados versionados. `MODO_EXECUCAO=replays`
refaz todos os replays (15–30 min). Para baixar e preparar os dados do zero a partir do TSE, use
`PREPARAR_DADOS=1` com `TSE_DATA_ROOT` apontando para uma pasta vazia. Detalhes em `codigo/README.md`.
"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def git(*args):
    return subprocess.run(['git', '-C', str(REPO), *args], check=True, capture_output=True).stdout


def arquivos_de_dados(raiz, anos):
    """Arquivos de processed/<ano>/ usados pelo notebook, em ordem estável."""
    # Manifestos (URL e SHA-256 de cada arquivo baixado do TSE): o replay confere a procedência por eles.
    for p in sorted((raiz / 'manifests').glob('*.json')):
        yield p
    for ano in anos:
        pasta = raiz / 'processed' / str(ano)
        if not pasta.is_dir():
            sys.exit(f'Faltam os dados processados de {ano}: {pasta}')
        for p in sorted(pasta.rglob('*')):
            rel = p.relative_to(pasta)
            if p.is_file() and p.name not in EXCLUIR_ARQUIVOS and not p.name.endswith(('.tmp', '.part')) \
                    and not any(parte.startswith(EXCLUIR_PASTAS) for parte in rel.parts):
                yield p


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dados', type=Path, default=None,
                    help='raiz dos dados do TSE (padrão: $TSE_DATA_ROOT ou /mnt/ssd1tb/inf425-tse)')
    ap.add_argument('--artigo', type=Path, help='PDF do artigo a incluir como artigo.pdf')
    ap.add_argument('--link-dados', default=None, help='link para os dados brutos (vai para o LEIAME)')
    ap.add_argument('--ref', default='HEAD', help='commit/árvore do código a empacotar (padrão: HEAD)')
    ap.add_argument('--saida', type=Path, default=REPO / 'entrega' / 'INF425_projecao_eleitoral.zip')
    args = ap.parse_args()

    dados = args.dados or Path(os.environ.get('TSE_DATA_ROOT', '/mnt/ssd1tb/inf425-tse'))
    if args.artigo and not args.artigo.is_file():
        sys.exit(f'Artigo não encontrado: {args.artigo}')
    if args.ref == 'HEAD' and git('status', '--porcelain').strip():
        print('Aviso: há mudanças sem commit; o pacote usa apenas o HEAD.', file=sys.stderr)

    anos = json.loads((REPO / 'configs' / 'study.json').read_text())['evaluation_years']
    commit = git('rev-parse', '--short', args.ref).decode().strip()
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    temp = args.saida.with_suffix('.zip.part')

    manifesto = []
    with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        # Código: exatamente o que está no commit, sem arquivos locais ignorados.
        with tarfile.open(fileobj=io.BytesIO(git('archive', '--format=tar', args.ref))) as tar:
            for m in tar.getmembers():
                if m.isfile():
                    info = zipfile.ZipInfo(f'codigo/{m.name}', date_time=time.localtime(m.mtime)[:6])
                    info.external_attr = (m.mode & 0o777 | 0o100000) << 16   # preserva o +x dos scripts
                    info.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(info, tar.extractfile(m).read())
        # Dados processados.
        for p in arquivos_de_dados(dados, anos):
            rel = p.relative_to(dados).as_posix()
            z.write(p, f'dados/{rel}')
            manifesto.append({'arquivo': rel, 'bytes': p.stat().st_size, 'sha256': sha256(p)})
        z.writestr('dados/MANIFESTO.json', json.dumps(
            {'commit': commit, 'anos': anos, 'arquivos': manifesto}, indent=2, ensure_ascii=False))
        if args.artigo:
            z.write(args.artigo, 'artigo.pdf')
        z.writestr('LEIAME.md', LEIAME.format(
            commit=commit, hoje=date.today().isoformat(),
            artigo_nota='' if args.artigo else ' (ainda não incluído neste pacote)',
            link_bruto=args.link_dados or 'baixados e conferidos pelo notebook com `PREPARAR_DADOS=1` '
                                          '(catálogo e hashes em `codigo/reproducibility/tse-snapshot.json`).'))
    temp.replace(args.saida)

    total = sum(m['bytes'] for m in manifesto)
    print(f'{args.saida}: {args.saida.stat().st_size / 2**20:.1f} MiB '
          f'(commit {commit}; {len(manifesto)} arquivos de dados, {total / 2**20:.1f} MiB sem compressão; '
          f'artigo {"incluído" if args.artigo else "ausente"})')


if __name__ == '__main__':
    main()
