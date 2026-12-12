#!/bin/sh
set -eu

source_dir=/opt/chinesethings-theme
target_dir=/var/www/html/wp-content/themes/chinesethings-smart-home

[ -f "$source_dir/style.css" ] || { echo "Theme source missing" >&2; exit 1; }
mkdir -p "$(dirname "$target_dir")"
# Replace only this theme directory. Keep the persistent plugins and uploads.
rm -rf "$target_dir"
cp -R "$source_dir" "$target_dir"
chown -R www-data:www-data "$target_dir"
