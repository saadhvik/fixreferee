resource "aws_glue_catalog_database" "taxi" {
  name = "fixreferee"
}

# Keep these columns in step with CLEAN in src/fixreferee/monthly.py. A test compares them.
resource "aws_glue_catalog_table" "clean_trips" {
  name          = "clean_trips"
  database_name = aws_glue_catalog_database.taxi.name
  table_type    = "EXTERNAL_TABLE"

  # Athena works out the months from this, so there is no crawler to run or pay for.
  parameters = {
    classification                   = "parquet"
    "projection.enabled"             = "true"
    "projection.month.type"          = "date"
    "projection.month.format"        = "yyyy-MM"
    "projection.month.range"         = "2022-01,NOW"
    "projection.month.interval"      = "1"
    "projection.month.interval.unit" = "MONTHS"
    "storage.location.template"      = "s3://${aws_s3_bucket.data.bucket}/clean/month=$${month}/"
  }

  partition_keys {
    name = "month"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.data.bucket}/clean/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = [
        ["vendorid", "bigint"],
        ["tpep_pickup_datetime", "timestamp"],
        ["tpep_dropoff_datetime", "timestamp"],
        ["payment_type", "bigint"],
        ["rate_code_clean", "bigint"],
        ["trip_distance", "double"],
        ["pulocationid", "bigint"],
        ["dolocationid", "bigint"],
        ["fare_amount", "double"],
        ["tip_amount", "double"],
        ["tolls_amount", "double"],
        ["total_amount", "double"],
        ["fare_parts_clean", "double"],
        ["trip_minutes_clean", "double"],
        ["is_valid", "boolean"],
        ["file_row_number", "bigint"],
      ]

      content {
        name = columns.value[0]
        type = columns.value[1]
      }
    }
  }
}

# A query that would read more than 5 GB is stopped.
resource "aws_athena_workgroup" "taxi" {
  name          = "fixreferee"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = true
    bytes_scanned_cutoff_per_query     = 5368709120
    publish_cloudwatch_metrics_enabled = false

    result_configuration {
      output_location = "s3://${aws_s3_bucket.results.bucket}/"
    }
  }
}

resource "aws_athena_named_query" "rejected" {
  name      = "Trips the query marks invalid, by month and vendor"
  workgroup = aws_athena_workgroup.taxi.name
  database  = aws_glue_catalog_database.taxi.name
  query     = <<-SQL
    select month, vendorid, count(*) as trips,
      count_if(not is_valid) as marked_invalid,
      round(sum(case when not is_valid then total_amount end), 2) as net_total_marked_invalid
    from clean_trips
    group by month, vendorid
    order by month, vendorid
  SQL
}
