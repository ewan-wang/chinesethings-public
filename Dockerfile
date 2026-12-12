ARG WORDPRESS_IMAGE=wordpress@sha256:344ca7cf3566d266d5dacdd71e3dd4fe9781b0063097fbb9972fe823412ae9e0
FROM ${WORDPRESS_IMAGE}

# The app's maintained code lives here. An init container copies this exact
# release into persistent /var/www/html/wp-content on each rollout.
COPY app/theme/ /opt/chinesethings-theme/
COPY docker/sync-theme.sh /usr/local/bin/sync-chinesethings-theme
COPY docker/wordpress-entrypoint.sh /usr/local/bin/chinesethings-entrypoint
COPY docker/bootstrap-wordpress.php /usr/local/bin/bootstrap-chinesethings-wordpress.php
RUN chmod 0755 /usr/local/bin/sync-chinesethings-theme /usr/local/bin/chinesethings-entrypoint \
    && php -l /usr/local/bin/bootstrap-chinesethings-wordpress.php
ENTRYPOINT ["/usr/local/bin/chinesethings-entrypoint"]
CMD ["apache2-foreground"]
