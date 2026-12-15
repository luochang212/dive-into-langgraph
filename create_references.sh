#!/bin/bash
# 将 Jupyter notebooks 转换为 markdown 格式

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"
SKILL_DIR="$SCRIPT_DIR/skills/dive-into-langgraph"
REFERENCES="$SKILL_DIR/references"
OUTPUT_DIR=$(mktemp -d)
trap 'rm -rf "$OUTPUT_DIR"' EXIT

CHECK=0
if [ "${1:-}" = "--check" ]; then
    CHECK=1
    shift
    if [ "$#" -gt 0 ]; then
        echo "--check compares the full Skill" >&2
        exit 2
    fi
fi

# Skill navigation defines the published subset of the book.
NOTEBOOKS=("$@")
if [ "$#" -eq 0 ]; then
    NOTEBOOKS=()
    while IFS= read -r nb; do
        NOTEBOOKS+=("$nb")
    done < <(sed -nE 's|.*\(references/([0-9]+\.[a-z_]+)\.md\).*|\1.ipynb|p' "$SKILL_DIR/SKILL.md")
    if [ "${#NOTEBOOKS[@]}" -eq 0 ]; then
        echo "No reference links in SKILL.md" >&2
        exit 1
    fi
fi

# 转换单个 notebook 并处理图片引用
convert_notebook() {
    local nb_path="$1"
    local filename
    filename=$(basename "$nb_path" .ipynb)
    local output_file="$OUTPUT_DIR/${filename}.md"

    echo "转换: $(basename "$nb_path") -> ${filename}.md"

    # 先用默认方式转换（会生成 *_files 文件夹）
    if uv run --locked jupyter nbconvert \
        --to markdown \
        --output-dir "$OUTPUT_DIR" \
        --output "${filename}.md" \
        "$nb_path" 2>&1; then
        echo "  ✅ 成功"
    else
        echo "  ❌ 失败"
        return 1
    fi

    # 将图片引用替换为注释（Bash 实现）
    test -s "$output_file"
    # 匹配 ![alt](xxx_files/image.png) 格式，替换为 <!-- IMAGE: xxx/image.png -->
    perl -pi -e 's/!\[[^]]*\]\((.+?)_files\/([^)]+)\)/<!-- IMAGE: $1\/$2 -->/g' "$output_file"
    # 只清理行尾和 EOF，不对脱离 notebook 单元格的代码块重新格式化
    perl -0777 -pi -e 's/[ \t]+$//mg; s/\n+\z/\n/' "$output_file"
}

for nb in "${NOTEBOOKS[@]}"; do
    if [ ! -f "$nb" ]; then
        echo "Missing notebook: $nb" >&2
        exit 1
    fi
    convert_notebook "$nb"
done

# Only publish Markdown. nbconvert image directories stay in the temporary directory.
mkdir "$OUTPUT_DIR/references"
mv "$OUTPUT_DIR"/*.md "$OUTPUT_DIR/references/"
if [ "$CHECK" -eq 1 ]; then
    diff -qr "$REFERENCES" "$OUTPUT_DIR/references"
else
    mkdir -p "$REFERENCES"
    cp "$OUTPUT_DIR/references/"*.md "$REFERENCES/"
fi
